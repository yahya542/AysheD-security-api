import time
import psutil
import re
import asyncio
import sys
from typing import List
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from contextlib import asynccontextmanager
from apiSEC.config import settings
from zoneinfo import ZoneInfo

from apiSEC.database import (
    Permission, RolePermission, init_db, get_db, User, UserRole, LoginLog, AsyncSessionLocal,
    LoginFailureReason, AccountLock,
    get_active_account_lock, record_failed_attempt, clear_account_lock,
    count_recent_failures, get_last_failure_time, seed_default_permissions,
)

from apiSEC.auth import (
    hash_password, verify_password, create_access_token, DUMMY_HASH,
    calibrate_bcrypt_time, get_bcrypt_time,
)
from apiSEC.schemas import (
    RegisterRequest, RegisterResponse,
    AddUserRequest, AddUserResponse,
    LoginRequest, LoginResponse,
    HealthResponse, ThreatLogsResponse, ThreatLogEntry,
    SuspendUserRequest, SuspendUserResponse, UserResponse, DeleteUserRequest, DeleteUserResponse, UpdateRolePermissionsRequest, UpdateRolePermissionsResponse,
    LoginLogResponse, UpdateRoleRequest, 
    LogoutRequest, LogoutResponse,
    UFWLogsResponse, UFWLogEntry
)
from apiSEC.dependencies import get_current_user, get_current_admin, get_current_superadmin, get_current_admin_or_superadmin, has_permission
from fastapi import APIRouter


ufw_pattern = re.compile(
    r'(\w{3}\s+\d{1,2}\s\d{2}:\d{2}:\d{2}).*?\[UFW\s+(BLOCK|ALLOW)\].*?SRC=(\d+\.\d+\.\d+\.\d+).*?IN=(\w+)'
)


def get_utc_time():
    return datetime.now(timezone.utc)

from contextlib import asynccontextmanager

start_time = time.time()


def _parse_cors_origins(value: str) -> list[str]:
    origins = [o.strip() for o in value.split(",") if o.strip()]
    return origins or ["http://localhost:8081"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with AsyncSessionLocal() as db:
        await seed_default_permissions(db)
    calibrate_bcrypt_time()
    await compute_chart_data()
    yield

app = FastAPI(
    title="AysheD Security Gateway",
    version="1.0.0",
    description="Identity Provider & API Gateway for AysheD",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=[
        {"name": "Authentication", "description": "User registration and login endpoints"},
        {"name": "Admin", "description": "Admin-only endpoints for monitoring and management"},
        {"name": "Super Admin", "description": "Super admin-only endpoints for system management"},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
admin_router = APIRouter(prefix="/admin", tags=["Admin"])
super_admin_router = APIRouter(prefix="/super-admin", tags=["Super Admin"])

bearer_scheme = {
    "type": "http",
    "scheme": "bearer",
    "bearerFormat": "JWT",
    "description": "Enter JWT token from auth/login",
}

app.openapi_extra = {
    "components": {
        "securitySchemes": {
            "BearerAuth": bearer_scheme
        }
    },
    "security": [{"BearerAuth": []}]
}

@app.get("/")
def read_root():
    return {"message": "Welcome to AysheD Security Gateway (apiSEC)", "version": "1.0.0"}


@auth_router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == payload.email))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )
    
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.user,
        full_name=payload.full_name,
        birth_place=payload.birth_place,
        birth_date=payload.birth_date.date() if payload.birth_date else None,
    )
    db.add(user)
    await db.commit()
    
    return RegisterResponse(message="Registration successful")


@auth_router.post("/add-user", response_model=AddUserResponse, status_code=status.HTTP_201_CREATED)
async def add_user(payload: AddUserRequest, db: AsyncSession = Depends(get_db),
                   current_user: User = Depends(get_current_superadmin)):
    result = await db.execute(select(User).where(User.email == payload.email))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return AddUserResponse(message="User created successfully", user=user)


def calculate_delay(failure_count: int) -> int:
    """Progressive delay after THRESHOLD_FAILURES is reached."""
    if failure_count < settings.THRESHOLD_FAILURES:
        return 0
    exponent = failure_count - settings.THRESHOLD_FAILURES
    delay = settings.BASE_DELAY_SECONDS * (2 ** exponent)
    return min(delay, settings.MAX_DELAY_SECONDS)


async def verify_password_async(plain_password: str, hashed_password: str) -> bool:
    return await asyncio.to_thread(verify_password, plain_password, hashed_password)


@auth_router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db), request: Request = None):
    ip = request.client.host if request and request.client else None
    ua = request.headers.get('user-agent') if request else None

    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()

    # 1. Cek FULL LOCK (account_locks)
    active_lock = await get_active_account_lock(db, str(user.id) if user else None)
    if active_lock:
        login_log = LoginLog(
            user_id=str(user.id) if user else None,
            email=payload.email,
            ip_address=ip,
            user_agent=ua,
            success=False,
            device_id=request.headers.get('x-device-id') if request else None,
            request_id=request.headers.get('x-request-id') if request else None,
            failure_reason=LoginFailureReason.locked,
            timestamp=get_utc_time()
        )
        db.add(login_log)
        try:
            await db.commit()
        except Exception as e:
            await db.rollback()
            print(f"[SYSTEM-WARN] Failed to write locked log to DB: {e}", file=sys.stderr)

        await asyncio.sleep(get_bcrypt_time())
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 2. Progressive delay applies only after THRESHOLD_FAILURES bad-password failures.
    #    rate_limited responses do NOT record a new failure; only actual bad_password attempts do.
    if user:
        failure_count = await count_recent_failures(db, str(user.id), settings.THRESHOLD_WINDOW_MINUTES)
        required_delay = calculate_delay(failure_count)
        if required_delay > 0:
            last_failure = await get_last_failure_time(db, str(user.id))
            if last_failure:
                if last_failure.tzinfo is None:
                    last_failure = last_failure.replace(tzinfo=timezone.utc)
                elapsed = (get_utc_time() - last_failure).total_seconds()
                if elapsed < required_delay:
                    login_log = LoginLog(
                        user_id=str(user.id),
                        email=payload.email,
                        ip_address=ip,
                        user_agent=ua,
                        success=False,
                        device_id=request.headers.get('x-device-id') if request else None,
                        request_id=request.headers.get('x-request-id') if request else None,
                        failure_reason=LoginFailureReason.rate_limited,
                        timestamp=get_utc_time()
                    )
                    db.add(login_log)
                    try:
                        await db.commit()
                    except Exception as e:
                        await db.rollback()
                        print(f"[SYSTEM-WARN] Failed to write rate_limited log to DB: {e}", file=sys.stderr)

                    await asyncio.sleep(get_bcrypt_time())
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid credentials",
                        headers={"WWW-Authenticate": "Bearer"},
                    )

    # 3. Verifikasi password (timing-safe jika user tidak ada)
    stored_hash = user.password_hash if user else DUMMY_HASH
    password_valid = await verify_password_async(payload.password, stored_hash)

    failure_reason = None
    if user and not user.is_active:
        failure_reason = LoginFailureReason.admin_suspended
    elif not user:
        failure_reason = LoginFailureReason.unknown_user
    elif not password_valid:
        failure_reason = LoginFailureReason.bad_password

    if failure_reason is not None:
        login_log = LoginLog(
            user_id=str(user.id) if user else None,
            email=payload.email,
            ip_address=ip,
            user_agent=ua,
            success=False,
            device_id=request.headers.get('x-device-id') if request else None,
            request_id=request.headers.get('x-request-id') if request else None,
            failure_reason=failure_reason,
            timestamp=get_utc_time()
        )
        db.add(login_log)
        try:
            await db.commit()
        except Exception as e:
            await db.rollback()
            print(f"[SYSTEM-WARN] Failed to write failed login_log to DB: {e}", file=sys.stderr)

        # Record lockout counter for actual bad password attempts (not unknown_user/suspended).
        if user and failure_reason == LoginFailureReason.bad_password:
            try:
                await record_failed_attempt(db, str(user.id))
            except Exception as e:
                await db.rollback()
                print(f"[SYSTEM-WARN] Failed to record_failed_attempt: {e}", file=sys.stderr)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user:
        try:
            await clear_account_lock(db, str(user.id))
        except Exception as e:
            await db.rollback()
            print(f"[SYSTEM-WARN] Failed to clear account lock: {e}", file=sys.stderr)

    login_log = LoginLog(
        user_id=str(user.id) if user else None,
        email=payload.email,
        ip_address=ip,
        user_agent=ua,
        success=True,
        device_id=request.headers.get('x-device-id') if request else None,
        request_id=request.headers.get('x-request-id') if request else None,
        timestamp=get_utc_time()
    )
    db.add(login_log)
    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        print(f"[SYSTEM-WARN] Failed to write success login_log to DB: {e}", file=sys.stderr)

    access_token = create_access_token(
        data={"sub": str(user.id), "role": user.role.value}
    )

    return LoginResponse(access_token=access_token, token_type="bearer")


@auth_router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user

@auth_router.get("/users", response_model=list[UserResponse])
async def get_users(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin)
):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return users

@auth_router.post("/logout", response_model=LogoutResponse)
async def logout(current_user: User = Depends(get_current_user)):
    # NOTE: JWT is stateless; logout is client-side token discard. For full revocation,
    # add a token blacklist (jti) store (Redis/DB) and check it in get_current_user.
    return LogoutResponse(message="Logged out successfully")


@admin_router.get("/logs", response_model=list[LoginLogResponse], tags=["Admin"])
async def get_login_logs(
    limit: int = 5000,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin)
):
    result = await db.execute(
        select(LoginLog)
        .order_by(LoginLog.timestamp.desc())
        .limit(limit)
    )
    logs = result.scalars().all()
    return logs

@admin_router.delete("/delete-user", response_model=DeleteUserResponse)
async def delete_user(
    payload: DeleteUserRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin_or_superadmin)
):
    result = await db.execute(select(User).where(User.id == str(payload.user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not await has_permission(db, current_user, "user:delete"):
        raise HTTPException(status_code=403, detail="Permission 'user:delete' required")
    if user.id == str(current_user.id):
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    await db.delete(user)
    await db.commit()
    return DeleteUserResponse(message=f"User {user.email} deleted", user_id=str(user.id))


@admin_router.get("/health", response_model=HealthResponse)
async def health_check(current_user: User = Depends(get_current_admin)):
    uptime = time.time() - start_time
    cpu = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory()
    
    return HealthResponse(
        status="healthy",
        uptime_seconds=uptime,
        cpu_percent=cpu,
        memory_percent=mem.percent,
        memory_available_mb=mem.available / (1024 * 1024)
    )

@admin_router.get("/threat-logs", response_model=ThreatLogsResponse)
async def get_threat_logs(current_user: User = Depends(get_current_admin)):
    log_path = settings.fail2ban_log_path
    threats = []
    
    try:
        with open(log_path, "r") as f:
            lines = f.readlines()
        
        ban_pattern = re.compile(
            r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) .*Ban (\d+\.\d+\.\d+\.\d+) .*\[(\w+)\]'
        )
        
        for line in reversed(lines[-1000:]):
            match = ban_pattern.search(line)
            if match:
                timestamp, ip, jail = match.groups()
                threats.append(ThreatLogEntry(
                    ip=ip,
                    jail=jail,
                    timestamp=timestamp,
                    failures=0
                ))
                if len(threats) >= 50:
                    break
    
    except FileNotFoundError:
        pass
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cannot read fail2ban log (permission denied)"
        )
    
    return ThreatLogsResponse(threats=threats, total=len(threats))

@admin_router.get("/ufw-logs", response_model=UFWLogsResponse)
async def get_ufw_logs(current_user: User = Depends(get_current_admin)):
    log_path = settings.ufw_log_path
    logs = []

    try:
        with open(log_path, "r") as f:
            lines = f.readlines()

        for line in reversed(lines[-1000:]):
            match = ufw_pattern.search(line)
            if match:
                timestamp, action, ip, interface = match.groups()
                logs.append(UFWLogEntry(
                    timestamp=timestamp,
                    ip=ip,
                    action=action,
                    interface=interface
                ))
                if len(logs) >= 50:
                    break

    except FileNotFoundError:
        pass
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cannot read UFW log (permission denied)"
        )

    return UFWLogsResponse(logs=logs, total=len(logs))


@admin_router.post("/suspend-user", response_model=SuspendUserResponse)
async def suspend_user(
    payload: SuspendUserRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin)
):
    result = await db.execute(select(User).where(User.id == str(payload.user_id)))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    if user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot suspend yourself"
        )
    
    user.is_active = False
    await db.commit()
    return SuspendUserResponse(
        message=f"User {user.email} suspended",
        user_id=user.id
    )


CHART_DATA = {"daily": [], "weekly": [], "monthly": []}

async def compute_chart_data():
    global CHART_DATA
    from datetime import datetime, timedelta, time
    from collections import defaultdict
    from apiSEC.database import AsyncSessionLocal
    db = AsyncSessionLocal()
    try:
        now = datetime.now(timezone.utc) + timedelta(hours=7)
        now = now.replace(tzinfo=None)
        today_midnight = datetime.combine(now.date(), time.min)
        thirty_days_ago = today_midnight - timedelta(days=30)
        result = await db.execute(
            select(LoginLog.timestamp, LoginLog.success).where(
                LoginLog.timestamp >= thirty_days_ago - timedelta(hours=7),
            )
        )
        timestamps = result.all()
        if not timestamps:
            CHART_DATA = {"daily": [], "weekly": [], "monthly": []}
            return

        yesterday = today_midnight - timedelta(days=1)
        seven_days_ago = today_midnight - timedelta(days=7)

        daily_map = defaultdict(lambda: {"success":0,"fail":0})
        weekly_map = defaultdict(lambda: {"success":0,"fail":0})
        monthly_map = defaultdict(lambda: {"success":0,"fail":0})

        for ts, success in timestamps:
            ts = ts + timedelta(hours=7)
            if ts >= today_midnight:
                key = ts.strftime("%H:00")
                if success: daily_map[key]["success"] += 1
                else: daily_map[key]["fail"] += 1
            if ts >= seven_days_ago:
                key = ts.strftime("%d %b")
                if success: weekly_map[key]["success"] += 1
                else: weekly_map[key]["fail"] += 1
            key = ts.strftime("%d %b")
            if success: monthly_map[key]["success"] += 1
            else: monthly_map[key]["fail"] += 1

        CHART_DATA = {
            "daily": [{"x": k, "success": v["success"], "fail": v["fail"]} for k, v in sorted(daily_map.items())],
            "weekly": [{"x": k, "success": v["success"], "fail": v["fail"]} for k, v in weekly_map.items()],
            "monthly": [{"x": k, "success": v["success"], "fail": v["fail"]} for k, v in monthly_map.items()],
        }
    finally:
        await db.close()

@app.get("/api/charts/login-summary")
async def get_login_summary(current_user: User = Depends(get_current_admin)):
    await compute_chart_data()
    return CHART_DATA

@admin_router.post("/unsuspend-user", response_model=SuspendUserResponse)
async def unsuspend_user(
    payload: SuspendUserRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin)
):
    result = await db.execute(select(User).where(User.id == str(payload.user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = True
    await db.commit()
    return SuspendUserResponse(message=f"User {user.email} unsuspended", user_id=user.id)

## super admin ##
@super_admin_router.put("/update-role")
async def update_role(payload: UpdateRoleRequest, db=Depends(get_db), current_user=Depends(get_current_superadmin)):
    result = await db.execute(select(User).where(User.id == str(payload.user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot change your own role")
    user.role = payload.new_role
    await db.commit()
    return {"message": f"User {user.email} role updated to {payload.new_role}"}

#super admin ##


@super_admin_router.put("/role-permissions", response_model=UpdateRolePermissionsResponse)
async def update_role_permissions(
    payload: UpdateRolePermissionsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superadmin),
):
    # Validasi permission names
    result = await db.execute(select(Permission))
    valid_perms = {p.name: p.id for p in result.scalars().all()}
    for pname in payload.permissions:
        if pname not in valid_perms:
            raise HTTPException(status_code=400, detail=f"Permission '{pname}' tidak ditemukan")

    # Hapus mapping lama untuk role ini
    await db.execute(
        delete(RolePermission).where(RolePermission.role == payload.role)
    )

    # Tambah mapping baru
    for pname in payload.permissions:
        db.add(RolePermission(role=payload.role, permission_id=valid_perms[pname]))
    await db.commit()

    return UpdateRolePermissionsResponse(
        message="Role permissions updated",
        role=payload.role,
        permissions=payload.permissions,
    )

@super_admin_router.get("/role-permissions/{role}", response_model=UpdateRolePermissionsResponse)
async def get_role_permissions(
    role: UserRole,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superadmin),
):
    result = await db.execute(
        select(Permission.name)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role == role)
    )
    perms = [row[0] for row in result.all()]
    return UpdateRolePermissionsResponse(
        message="Role permissions retrieved",
        role=role,
        permissions=perms,
    )

@super_admin_router.get("/permissions", response_model=List[str])
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superadmin),
):
    result = await db.execute(select(Permission.name))
    return [row[0] for row in result.all()]


app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(super_admin_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
