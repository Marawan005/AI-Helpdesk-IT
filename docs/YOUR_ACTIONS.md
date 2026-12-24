# Things only you can do

Claude cannot do these: they need your administrator rights, your accounts or other people.

## 1. Install Docker (needed for `docker compose up`, a must-have)
In PowerShell **as Administrator**, then restart the laptop:
```powershell
wsl --install
```
After the restart:
```powershell
winget install Docker.DockerDesktop
```
A restart stops running evaluations. They resume where they stopped.

## 2. Install gitleaks (needed before the first commit)
```powershell
winget install Gitleaks.Gitleaks
```

## 3. GitHub (needed for CI evidence)
Create an empty **private** repository and send its URL.

## 4. Five or more test users (C3)
Follow `docs/user_testing/PROTOCOL.md`. About 15 minutes each. Record real answers only.

## 5. Human labels for the judge (C9)
Follow `docs/LABELLING.md`: about 20 items first, then 50 new ones. One or two people, about 1 hour in total.

## 6. Check the Qwen 2.5 3B licence
`qwen2.5:3b` is under the Qwen Research License (non-commercial). Confirm your course allows it.

## 7. Review the held-out cases (recommended)
Read `evals/heldout/` yourselves and fix anything wrong. Do not use them to tune prompts.
