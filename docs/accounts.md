# Accounts and viewer profiles

Guest viewing remains available. Register at `/account` to create an account and its first profile. Profile creation, editing, PIN changes, removal, and account deletion require the account password. A PIN unlock lasts 15 minutes for that session. Profile data endpoints must use `accessible_profile` to enforce ownership and PIN access.

Passwords and PINs use Argon2id. Access and refresh tokens are random opaque values stored only as hashes in the database. Access lasts 15 minutes; refresh tokens rotate on use, and replay revokes the session. Sessions expire after 30 days and can be revoked from the account page. Cookies are HTTP only and use Secure in production. Mutations require an Origin in `ALLOWED_ORIGINS`.

Set `FRONTEND_URL` to the public frontend origin and configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and optionally `SMTP_USERNAME` / `SMTP_PASSWORD` for password reset email. The SMTP connection requires STARTTLS. Without SMTP, the reset endpoint returns the same generic response but cannot deliver a link. Use HTTPS and same-site frontend/API origins in production; configure `ALLOWED_ORIGINS` with the exact frontend origin.

After running migrations, create a super administrator interactively:

```powershell
uv run --project backend python backend/scripts/create_admin.py --email admin@example.com --name Administrator
```

The command prompts for the password and refuses to modify an existing account. Never put passwords in command arguments or commit environment files. Role permissions are seeded by migration `20261216_05` and checked server side through `require_permission`.
