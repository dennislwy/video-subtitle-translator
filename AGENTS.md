## For non-claude code agents only
- follow coding rules in `.claude/rules`

## Git Commit Guidelines

Do NOT include attribution lines like:
- "Generated with [Claude Code](https://claude.ai/code)"
- "via [Happy](https://happy.engineering)"
- "Co-Authored-By: Claude <noreply@anthropic.com>"
- "Co-Authored-By: Happy <yesreply@happy.engineering>"

## Multilingual README sync

Whenever you edit root `README.md`, regenerate every translated copy under `docs/readme/` in the same pass so they stay in sync:

- `docs/readme/README_CN.md` (简体中文)
- `docs/readme/README_TW.md` (繁體中文)
- `docs/readme/README_JA.md` (日本語)
- `docs/readme/README_KO.md` (한국어)
- `docs/readme/README_MY.md` (Malay)

Preserve structure, badges, code blocks, and commands, adjust relative paths for `docs/readme/`