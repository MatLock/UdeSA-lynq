# lynq-iam

[![CI](https://github.com/MatLock/UdeSA-lynq/actions/workflows/lynq-iam-test-workflow.yaml/badge.svg)](https://github.com/MatLock/UdeSA-lynq/actions/workflows/lynq-iam-test-workflow.yaml)
[![Coverage](https://raw.githubusercontent.com/MatLock/UdeSA-lynq/main/.github/badges/jacoco.svg)](https://github.com/MatLock/UdeSA-lynq/actions/workflows/lynq-iam-test-workflow.yaml)

Identity and Access Management service for the Lynq platform. Issues short-lived JWT access tokens and opaque, Redis-backed refresh tokens, and exposes endpoints for registration, login (by username or email), token refresh, token validation, password update, and pre-registration availability checks for usernames and emails.

It has no public route of its own. The browser's auth calls arrive relayed by `lynq-bff` — same paths, same bodies, same headers — and `lynq-app-backend` calls `/auth/user-info` from inside the cluster to resolve the caller on every request. Nothing about the API below changes because of that: every credential is still checked here, by the filters and the service, exactly as if the caller were the browser.

---

## Table of contents

- [Technologies](#technologies)
- [Architecture](#architecture)
- [Request lifecycle](#request-lifecycle)
- [Authentication flows](#authentication-flows)
  - [Registration](#1-registration)
  - [Login](#2-login)
  - [Access token refresh](#3-access-token-refresh)
- [API reference](#api-reference)
- [Sample requests](#sample-requests)
- [Running locally](#running-locally)
- [Running with Docker](#running-with-docker)
- [Configuration](#configuration)
- [Observability](#observability)
- [Project layout](#project-layout)

---

## Technologies

| Area              | Stack                                                                 |
| ----------------- | --------------------------------------------------------------------- |
| Language / JDK    | Java 21                                                               |
| Framework         | Spring Boot 4.0.6 (Web, Data JPA, Data Redis, Security, Actuator, AOP) |
| Web server        | Jetty (Tomcat excluded)                                               |
| Persistence       | MySQL 9, Hibernate / Spring Data JPA, Liquibase migrations            |
| Cache / sessions  | Redis 7 (refresh tokens, revoked access tokens)                               |
| Security          | JJWT 0.13 (HMAC-SHA signed access tokens), Argon2id password hashing  |
| Validation        | Hibernate Validator, Bean Validation (Jakarta)                        |
| Docs              | springdoc-openapi (Swagger UI)                                        |
| Logging           | Log4j2 + SLF4J MDC for per-request correlation IDs                    |
| Metrics           | Micrometer + Prometheus registry                                      |
| Build             | Maven (Spring Boot plugin), Dockerfile on `eclipse-temurin:21-jre-alpine` |
| Tests             | JUnit Jupiter, Spring Security / Redis test starters                  |

---

## Architecture

```
                            ┌───────────────────────────┐
                            │  Client (HTTP): lynq-bff  │
                            │  relaying the browser, or │
                            │  lynq-app-backend         │
                            └─────────────┬─────────────┘
                                          │  Authorization, lynq-request-uuid
                                          ▼
                ┌───────────────────────────────────────────────────┐
                │                  Servlet filters                  │
                │   1. RequestUuidFilter        (all routes)        │
                │   2. AuthHeaderExistenceFilter (protected routes) │
                │   3. AuthHeaderValidationFilter (JWT-only routes) │
                └─────────────┬─────────────────────────────────────┘
                              │
                              ▼
                ┌─────────────────────────────────┐
                │       AuthController            │  @RestController, /auth/*
                └─────────────┬───────────────────┘
                              │
                              ▼
                ┌─────────────────────────────────┐
                │           AuthService           │  orchestrates auth use cases
                └──┬─────────────┬────────────────┘
                   │             │              │
                   ▼             ▼              ▼
        ┌────────────────┐ ┌──────────┐ ┌──────────────────┐
        │  UserService / │ │ JWT      │ │  RedisService    │
        │  UserRepo (JPA)│ │ Service  │ │  (refresh tokens)│
        └────────┬───────┘ └────┬─────┘ └────────┬─────────┘
                 ▼              ▼                ▼
            ┌────────────┐ ┌────────┐       ┌────────┐
            │ MySQL      │ │ HMAC   │       │ Redis  │
            │ users +    │ │ secret │       │ refresh│
            │ user_roles │ └────────┘       └────────┘
            └────────────┘
```

**Layers**

- **Controller** (`controller/`) — thin HTTP layer. The interface (`AuthController`) carries OpenAPI annotations; the implementation (`AuthControllerImpl`) maps HTTP verbs to service calls and wraps responses in `GlobalRestResponse<T>`.
- **Service** (`service/`) — business logic. `AuthService` is the orchestrator; `UserService` owns user CRUD; `RedisService` owns the refresh-token store.
- **Security** (`security/`) — `JWTService` signs and verifies access tokens; `RefreshTokenGenerator` produces 64-byte URL-safe opaque tokens.
- **Filters** (`filter/`) — cross-cutting request handling registered via `FilterConfig` with explicit ordering.
- **Aspect** (`aspect/`) — `@AuditLog` annotation + `LogAspect` produce structured entry/exit logs around annotated methods.
- **Model / Repository** (`model/`, `repository/`) — JPA entities and Spring Data interfaces. `Role`
  (`R_CANDIDATE`, `R_COMPANY`) is an `@ElementCollection` of `UserEntity` mapped to `user_roles`, and
  is fetched eagerly on purpose: every operation that mints a token reads it, and it is at most two rows.
- **Exception handling** (`exceptions/`, `controller/handler/`) — domain exceptions mapped to consistent error responses by `ControllerExceptionHandler`.
- **Migrations** (`resources/changelog/`) — Liquibase changelogs run on startup.

---

## Request lifecycle

Every request passes through an ordered filter chain before reaching a controller:

| Order | Filter                       | Scope                                                                          | Purpose                                                                 |
| :---: | ---------------------------- | ------------------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| 0     | `RequestUuidFilter`          | `/*`                                                                           | Require `lynq-request-uuid` header; bind it to SLF4J MDC for log correlation. |
| 1     | `AuthHeaderExistenceFilter`  | `/auth/validate`, `/auth/refresh`, `/auth/update-password`, `/auth/user-info`   | 401 if `Authorization` is missing or blank.                             |
| 2     | `AuthHeaderValidationFilter` | `/auth/validate`, `/auth/update-password`, `/auth/user-info`                    | 401 if the bearer JWT is invalid or expired.                            |

`/auth/refresh` deliberately skips JWT validation — the access token may already be expired; the refresh token is validated against Redis inside `AuthService`.

Public routes (`/auth/register`, `/auth/login/username`, `/auth/login/email`, `/auth/check-username`, `/auth/check-email`) still require `lynq-request-uuid`.

---

## Authentication flows

The three core flows below use Mermaid sequence diagrams (rendered natively by GitHub).

### 1. Registration

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant F as RequestUuidFilter
    participant Ctrl as AuthController
    participant Svc as AuthService
    participant U as UserService
    participant DB as MySQL
    participant J as JWTService
    participant R as RedisService

    C->>F: POST /auth/register<br/>headers: lynq-request-uuid<br/>body: {username, password, email, role}
    F->>Ctrl: forward (MDC requestId set)
    Ctrl->>Svc: registerUser(username, password, email, role)
    Svc->>U: createUser(...)
    U->>U: validate uniqueness (username, email)
    U->>U: Argon2id.encode(password)
    U->>DB: INSERT user (UUIDv7 id) + user_roles row
    DB-->>U: row persisted
    U-->>Svc: UserEntity
    Svc->>J: generateAccessToken(user) [15 min, HS256, roles claim]
    Svc->>R: SET refresh:{token} = userId  (TTL 30d)
    Svc-->>Ctrl: UserRestResponse {id, username, email, accessToken, refreshToken}
    Ctrl-->>C: 201 Created
```

### 2. Login

Username and email login are symmetric — only the lookup field differs.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant Ctrl as AuthController
    participant Svc as AuthService
    participant Repo as UserRepository
    participant DB as MySQL
    participant J as JWTService
    participant R as RedisService

    C->>Ctrl: POST /auth/login/username (or /login/email)<br/>{username|email, password}
    Ctrl->>Svc: loginByUsername/Email(...)
    Svc->>Repo: findByUsername / findByEmail
    Repo->>DB: SELECT
    alt user not found
        DB-->>Repo: empty
        Svc-->>Ctrl: throw UserNotFoundException
        Ctrl-->>C: 403 "Invalid username/email or password"
    else user found
        DB-->>Repo: UserEntity
        Repo-->>Svc: UserEntity
        Svc->>Svc: PasswordEncoder.matches(input, stored hash)
        alt password mismatch
            Svc-->>Ctrl: throw InvalidPasswordException
            Ctrl-->>C: 403 "Invalid username/email or password"
        else password ok
            opt hash is not Argon2id yet
                Svc->>DB: UPDATE password with an Argon2id hash
            end
            Svc->>J: generateAccessToken(user)
            Svc->>R: SET refresh:{newToken} = userId (TTL 30d)
            Svc-->>Ctrl: UserRestResponse {accessToken, refreshToken, ...}
            Ctrl-->>C: 200 OK
        end
    end
```

#### Account lock

Each login attempt increments `login-attempts:{userId}` in Redis and a successful one deletes it. After 5
failures in a row (`lynq.security.login.max-attempts`) the account answers 429 with `Retry-After` for 15
minutes (`lynq.security.login.lock-minutes`), even with the right password. Attempts made while locked do
not extend the lock, and open sessions keep working.

#### Password hashing

New passwords are hashed with Argon2id. Hashes stored before that are BCrypt: they still verify, and the
first successful login of each user replaces theirs. `users.password_algorithm` (`ARGON2`, `BCRYPT`) is
derived from the hash by MySQL and shows how far the migration is:

```sql
SELECT password_algorithm, COUNT(*) FROM lynq_iam_db.users GROUP BY password_algorithm;
```

Once no row says `BCRYPT`, the BCrypt encoder in `SecurityConfig` and the column can be removed.

### 3. Access token refresh

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant F1 as RequestUuidFilter
    participant F2 as AuthHeaderExistenceFilter
    participant Ctrl as AuthController
    participant Svc as AuthService
    participant R as RedisService
    participant Repo as UserRepository
    participant J as JWTService

    C->>F1: POST /auth/refresh<br/>Authorization: Bearer {refreshToken}
    F1->>F2: lynq-request-uuid bound to MDC
    Note over F2: JWT validation skipped here<br/>(refresh tokens are opaque)
    F2->>Ctrl: forward (Authorization non-blank)
    Ctrl->>Svc: generateNewAccessToken(refreshToken)
    Svc->>R: GET refresh:{refreshToken}
    alt token unknown / expired
        R-->>Svc: null
        Svc-->>Ctrl: throw ForbiddenException("Invalid refresh token")
        Ctrl-->>C: 403
    else token valid
        R-->>Svc: userId
        Svc->>Repo: findById(userId)
        Repo-->>Svc: UserEntity
        Svc->>J: generateAccessToken(user)  [new 15-min JWT]
        Svc-->>Ctrl: AccessTokenRefreshedResponse {accessToken}
        Ctrl-->>C: 200 OK
    end
```

> Note: the existing refresh token is **not** rotated — it remains valid until its 30-day Redis TTL expires or the session is logged out.

### 4. Logout

`POST /auth/logout` takes `{refreshToken, accessToken}`, both optional. It deletes `refresh:{refreshToken}`
and stores the access token id (`jti`) under `revoked-access:{jti}` until that token would have expired.
`/auth/validate`, `/auth/user-info` and `/auth/update-password` reject a revoked token, and since every
backend resolves its caller through `/auth/user-info`, it stops working across the platform. Only that
session ends: the ones on other devices keep their own tokens.

Changing the password takes the current one, whose failures count towards the account lock, and does
close them all: it deletes every `refresh:*` key of the user and stores the
time under `access-valid-from:{userId}`, so access tokens issued before it are rejected. The response
carries the tokens the caller goes on with.

---

## API reference

Base path: `/lynq-iam` (Spring `server.servlet.context-path`).
All requests must include the `lynq-request-uuid` header.

| Method | Path                          | Auth header required | Description                                  |
| ------ | ----------------------------- | -------------------- | -------------------------------------------- |
| POST   | `/auth/register`              | —                    | Create user with the role in the body, return user + access + refresh. |
| POST   | `/auth/login/username`        | —                    | Login by username + password.                |
| POST   | `/auth/login/email`           | —                    | Login by email + password.                   |
| POST   | `/auth/refresh`               | Bearer refresh token | Issue a new 15-min access token.             |
| POST   | `/auth/logout`                | Tokens in the body   | Delete the refresh token and revoke the access token. |
| GET    | `/auth/validate`              | Bearer access token  | Returns `true` if the access token is valid. |
| PATCH  | `/auth/update-password`       | Bearer access token  | Check the current password, set the new one, return fresh tokens. |
| GET    | `/auth/user-info`              | Bearer access token  | Return user identity (id, username, email) and roles extracted from the access token. |
| GET    | `/auth/check-username`         | —                    | Check whether a username has a valid format and is available. |
| GET    | `/auth/check-email`            | —                    | Check whether an email has a valid format and is available. |

The two `check-*` endpoints are public (no bearer token) but, like every route, still require the `lynq-request-uuid` header. They accept the value to test as a query parameter (`?username=` / `?email=`) and always return `200 OK` with a body describing the result — validation failures are reported in the payload rather than as HTTP errors:

```json
{ "success": true, "data": { "valid": false, "reason": "Username is already taken" } }
```

`reason` is `null` when `valid` is `true`. The checks applied are:

| Endpoint         | Rules                                                                    |
| ---------------- | ------------------------------------------------------------------------ |
| `/auth/check-username` | Not blank; length 3–20 characters; not already taken.              |
| `/auth/check-email`    | Not blank; max 100 characters; valid email format; not already taken. |

OpenAPI / Swagger UI is exposed at `/lynq-iam/swagger-ui.html` (springdoc default).

Responses are wrapped in `GlobalRestResponse<T>`:

```json
{ "success": true, "data": { ... } }
```

---

## Sample requests

> Substitute `$UUID` with any UUID you generate per request (e.g. `uuidgen`).

**Register**

```bash
curl -X POST http://localhost:8080/lynq-iam/auth/register \
  -H "Content-Type: application/json" \
  -H "lynq-request-uuid: $UUID" \
  -d '{
    "username": "johndoe",
    "password": "P@ssw0rd123",
    "email": "johndoe@example.com",
    "role": "R_CANDIDATE"
  }'
```

**Login by username**

```bash
curl -X POST http://localhost:8080/lynq-iam/auth/login/username \
  -H "Content-Type: application/json" \
  -H "lynq-request-uuid: $UUID" \
  -d '{ "username": "johndoe", "password": "P@ssw0rd123" }'
```

**Login by email**

```bash
curl -X POST http://localhost:8080/lynq-iam/auth/login/email \
  -H "Content-Type: application/json" \
  -H "lynq-request-uuid: $UUID" \
  -d '{ "email": "johndoe@example.com", "password": "P@ssw0rd123" }'
```

**Refresh access token**

```bash
curl -X POST http://localhost:8080/lynq-iam/auth/refresh \
  -H "lynq-request-uuid: $UUID" \
  -H "Authorization: Bearer $REFRESH_TOKEN"
```

**Validate access token**

```bash
curl http://localhost:8080/lynq-iam/auth/validate \
  -H "lynq-request-uuid: $UUID" \
  -H "Authorization: Bearer $ACCESS_TOKEN"
```

**Update password**

```bash
curl -X PATCH http://localhost:8080/lynq-iam/auth/update-password \
  -H "Content-Type: application/json" \
  -H "lynq-request-uuid: $UUID" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -d '{ "currentPassword": "P@ssw0rd123", "newPassword": "N3wP@ssw0rd!" }'
```

**Get user info from access token**

```bash
curl http://localhost:8080/lynq-iam/auth/user-info \
  -H "lynq-request-uuid: $UUID" \
  -H "Authorization: Bearer $ACCESS_TOKEN"
```

Sample success response:

```json
{
  "success": true,
  "data": {
    "id": "0190d1b0-8b3a-7c00-9f01-1b2c3d4e5f60",
    "username": "johndoe",
    "email": "johndoe@example.com"
  }
}
```

**Check username availability**

```bash
curl "http://localhost:8080/lynq-iam/auth/check-username?username=johndoe" \
  -H "lynq-request-uuid: $UUID"
```

**Check email availability**

```bash
curl "http://localhost:8080/lynq-iam/auth/check-email?email=johndoe@example.com" \
  -H "lynq-request-uuid: $UUID"
```

Sample response (either check):

```json
{
  "success": true,
  "data": {
    "valid": false,
    "reason": "Username is already taken"
  }
}
```

**Sample success response (login / register)**

```json
{
  "success": true,
  "data": {
    "id": "0190d1b0-8b3a-7c00-9f01-1b2c3d4e5f60",
    "username": "johndoe",
    "email": "johndoe@example.com",
    "creationDate": "2026-06-02T19:30:00Z",
    "accessToken": "eyJhbGciOiJIUzI1NiJ9...",
    "refreshToken": "Q2hhbm5lbF9yZWZyZXNoX3Rva2VuX2V4YW1wbGU..."
  }
}
```

**Sample error response**

```json
{
  "success": false,
  "data": null,
  "error": "Invalid username or password"
}
```

---

## Running locally

**Prerequisites**

- JDK 21
- Maven 3.9+
- A reachable MySQL 9 (database `lynq_iam_db`) and Redis 7

The default profile in `application.yaml` is preconfigured for `localhost:3306` (MySQL) and `localhost:6379` (Redis) with username `root` / password `password` for MySQL and `root` / `password` for Redis. Override these if your local instances differ.

**Steps**

```bash
# 1. Start MySQL and Redis however you prefer (Homebrew, Docker, etc.)
#    Easiest path: use just the data services from the repo-root compose file:
docker compose -f ../docker-compose.yaml up -d mysql redis

# 2. Build and run
./mvnw clean package
java -jar target/lynq-iam.jar

# Or run directly:
./mvnw spring-boot:run
```

Liquibase will create the schema and the `users` and `user_roles` tables on first startup.

Accounts created before roles existed are filled in by `scripts/backfill-user-roles.sql`, run by hand
once per environment (see `scripts/README.md`).

Service URLs:
- API: `http://localhost:8080/lynq-iam`
- Actuator / Prometheus: `http://localhost:8081/actuator`
- Swagger UI: `http://localhost:8080/lynq-iam/swagger-ui.html`

---

## Running with Docker

The repo-root `docker-compose.yaml` provisions the app, MySQL, and Redis together. Run the compose commands from the repository root (one level up from this module):

```bash
# Build the jar first (the image just COPYs it in)
./mvnw clean package

# Bring everything up from the repo root
cd ..
docker compose up --build
```

To override credentials, pass them via env vars or a `.env` file alongside the compose file (at the repo root):

```env
DB_USERNAME=root
DB_PASSWORD=password123
REDIS_USERNAME=
REDIS_PASSWORD=
```

Healthchecks gate startup so `lynq-iam` only boots once MySQL and Redis report healthy.

To stop and wipe data:

```bash
docker compose down -v
```

---

## Configuration

Two profiles ship with the project:

- **`application.yaml`** (default) — local development; hard-coded credentials suitable only for a local machine.
- **`application-production.yaml`** — driven entirely by environment variables:

| Variable          | Used by              |
| ----------------- | -------------------- |
| `DB_URL`          | `spring.datasource.url` (JDBC URL) |
| `DB_USERNAME`     | MySQL user           |
| `DB_PASSWORD`     | MySQL password       |
| `REDIS_ADDRESS`   | Redis host           |
| `REDIS_PORT`      | Redis port           |
| `REDIS_USERNAME`  | Redis ACL username   |
| `REDIS_PASSWORD`  | Redis ACL password   |

Activate the production profile by setting `SPRING_PROFILES_ACTIVE=production`.

**Token configuration** (in `application.yaml` under `lynq.security.jwt`):

- `secret` — HMAC signing key for access tokens. Tokens are always HS256; any other `alg`, `none` included, is rejected.
- `access-token-expiration-minutes` — default `15`.
- `refresh-token-expiration-days` — default `30` (also enforced as the Redis TTL).

---

## Observability

- **Logs** — Log4j2 (`log4j2-spring.xml`). Every entry includes the `requestId` MDC key set by `RequestUuidFilter`, making it trivial to correlate logs for a single request across services.
- **Audit logs** — methods annotated with `@AuditLog` are wrapped by `LogAspect`, which records method entry, arguments (sanitized), and outcome.
- **Health** — `/actuator/health` with `liveness` and `readiness` probes enabled, exposed on the management port (`8081`).
- **Metrics** — `/actuator/prometheus` exports Micrometer metrics in Prometheus format.

---

## Project layout

```
src/
├── main/
│   ├── java/com/lynq/iam/
│   │   ├── LynqIamApplication.java
│   │   ├── aspect/        # @AuditLog + LogAspect
│   │   ├── config/        # App, Security, Redis, Filter beans
│   │   ├── controller/    # AuthController interface + impl, DTOs, error handler
│   │   ├── exceptions/    # Domain exceptions
│   │   ├── filter/        # Request UUID + auth header filters
│   │   ├── model/         # JPA entities
│   │   ├── repository/    # Spring Data repositories
│   │   ├── security/      # JWTService, RefreshTokenGenerator
│   │   └── service/       # AuthService, UserService, RedisService
│   └── resources/
│       ├── application.yaml
│       ├── application-production.yaml
│       ├── log4j2-spring.xml
│       └── changelog/     # Liquibase DDL
└── test/
    └── java/com/lynq/iam # JUnit tests
```