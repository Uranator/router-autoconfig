# Contributing Guide

## Git Workflow

### Branching Strategy

| Branch | Purpose |
|--------|---------|
| `main` | Stable releases only — protected, no direct pushes |
| `dev` | Integration branch for ongoing development |
| `feature/<name>` | Feature branches off `dev` (e.g., `feature/add-telegram-pool`) |
| `fix/<name>` | Bug fix branches off `dev` |
| `release/<version>` | Release preparation branches off `dev` |

**Flow:** `feature/*` → `dev` → `release/*` → `main`

### Commit Convention

Use **Conventional Commits** format:

```
<type>(<scope>): <description>
```

**Types:**
- `feat` — new feature
- `fix` — bug fix
- `docs` — documentation only
- `refactor` — code restructuring, no behavior change
- `chore` — build, deps, tooling
- `ci` — CI/CD changes
- `test` — tests

**Examples:**
```
feat(routing): add telegram to vpn pool
fix(dns): resolve sing-box legacy format
docs(git): add standard git workflow and gitignore
refactor(builder): extract config generator
chore(deps): update sing-box to 1.12
```

### Push Rules

1. **Always rebase before push:**
   ```bash
   git pull --rebase origin main
   # or for dev branch:
   git pull --rebase origin dev
   ```

2. **Never push secrets** — use `REDACTED` placeholders in configs:
   ```ini
   uuid = REDACTED
   reality_public_key = REDACTED
   reality_short_id = REDACTED
   hwid = REDACTED
   ```

3. **Run quality checks locally first:**
   ```bash
   # Example - adjust to project tooling
   make lint
   make test
   ```

### PR Requirements

- Target `dev` branch (not `main`)
- Clear title following Conventional Commits
- Description: what changed, why, testing done
- No secrets in diff — verify with `git diff`
- CI must pass

### Secrets Management

- **Never commit real keys, UUIDs, HWIDs, or passwords**
- Use `.gitignore` patterns: `*.key`, `*.pem`, `*secret*`, `configs/*.conf.bak`
- In committed configs, replace sensitive values with `REDACTED`
- Real secrets go in CI/CD secret stores (GitHub Secrets, Vault, etc.)

### Local Development

```bash
# Clone with submodules
git clone --recurse-submodules https://github.com/.../router-autoconfig.git

# Create feature branch
git checkout dev
git pull --rebase origin dev
git checkout -b feature/my-feature

# Work, commit, push
git add .
git commit -m "feat(scope): description"
git push -u origin feature/my-feature

# Open PR to dev
```

---

## Quick Reference

| Action | Command |
|--------|---------|
| Start new feature | `git checkout dev && git pull --rebase && git checkout -b feature/xyz` |
| Update feature branch | `git fetch origin && git rebase origin/dev` |
| Commit | `git add -A && git commit -m "type(scope): msg"` |
| Push safely | `git pull --rebase origin dev && git push` |
| Check for secrets | `git diff --cached | grep -iE "(uuid|key|secret|password|hwid)"` |

---

*Keep this guide updated as workflow evolves.*