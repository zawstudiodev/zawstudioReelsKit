# Security

## Reporting a problem

Do not open a public issue for vulnerabilities or data leaks.
Use **Report a vulnerability** in the Security tab of the repository, or contact the maintainers privately.

Include the version, the steps to reproduce and the impact. We will answer as soon as we can.

## What matters most

- writing files outside the project folder,
- running commands built from untrusted data, such as file names or addresses in a configuration,
- exposing cookies, tokens or session data.

## Rules for users

- Never commit `cookies.txt`, API keys or passwords. `.gitignore` already covers the data folders.
- Download material only when you have the right to use it.
