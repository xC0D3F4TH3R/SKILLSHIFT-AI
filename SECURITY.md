# Security Policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Please **do not** open a public issue. Use GitHub's
["Report a vulnerability"](../../security/advisories/new) form on the Security tab.
You will receive a response within a few days.

## Scope notes

skillshift copies files from a source you choose into agent directories. It never executes skill
scripts. Skills are instructions that agents may later *run* - only convert skills from sources you
trust, and review the output (especially `scripts/`) before use. Remote sources are fetched with a
shallow `git clone` into a temporary directory that is deleted afterwards.
