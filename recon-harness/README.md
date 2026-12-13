# recon-harness

A scope-locked, safety-gated recon assistant for a lab you own.

A small local language model proposes what to run. A deterministic Python harness decides
whether it is allowed, runs it, and proves the result. The model never touches a shell, never
picks a target, and never reaches a host outside the scope you set in code. Read-only by default;
anything that attacks a target waits for a human to approve it.

Built for learning penetration testing on my own VirtualBox lab (Kali plus deliberately
vulnerable practice targets). It is a defensive, educational tool: the interesting part is the
guardrails, not the attacks.

> **Authorization:** only ever point this at machines you own or are explicitly authorized to
> test. The scope lock is a safety net, not permission. Default scope is the VirtualBox host-only
> network (`192.168.56.0/24`) and localhost. Change it in `harness.py` to match your lab.

---

## The safety model

Every request passes the same checks before anything runs. This is the whole point of the project.

| Guardrail | What it does |
|---|---|
| **Scope lock** | A target is refused unless it is inside the networks hardcoded in `harness.py`. Hosts are read only from a URL's netloc or a whole-argument target, so a path like `/wp-login.php` is never mistaken for a host. Off-scope IPs, hostnames, CIDRs wider than scope, `user@host` tricks and `host/path` tricks are all refused. |
| **No shell, ever** | Arguments travel to the lab box as JSON over an SSH stdin pipe and are run with `os.execvp`. No argument passes through a local shell, SSH, or the remote shell, so characters like `& % < >` cannot be mangled and nothing can be injected. |
| **Structured calls only** | The model emits one `{"tool": ..., "args": [...]}` object. There is no free-form command string to exploit, and only an allowlist of tools can run. |
| **Exec and file denylist** | Flags that would run a command, read or write a file, or reach another host are refused, including glued short flags (`-x1.2.3.4`) and option bundles (`nmap -sVC`). |
| **Approval gate** | Login and password attacks (`hydra`, `wpscan` password mode) are marked intrusive. The harness never launches one on its own: it scope-validates the call and returns `needs_confirm`, and the operator runs the confirmed command themselves (`harness.py call <target> '<json>' --confirm`). Everything else is read-only. |
| **Verify step** | A finding is only marked `VERIFIED` when a second, independent scan reproduces the exact version banner. Findings that do not reproduce are listed as unverified. |
| **Evidence trail** | Every command and its raw output is written to a per-engagement folder, so each line in the report points at the scan that produced it. |

---

## How a request flows

```mermaid
flowchart LR
    M["Local LLM<br/>(proposes one JSON call)"] --> C

    subgraph HARNESS["harness.py (deterministic, no shell)"]
        direction TB
        C{"scope lock<br/>in scope?"} -->|no| X["refuse"]
        C -->|yes| F{"flag + tool<br/>allowlist ok?"}
        F -->|no| X
        F -->|yes| I{"intrusive<br/>tool?"}
        I -->|"yes, not approved"| A["needs_confirm<br/>(wait for human)"]
        I -->|"no / approved"| T["JSON over SSH stdin<br/>to os.execvp"]
    end

    T --> K["real tool on the lab box<br/>(nmap, ffuf, nikto, ...)"]
    K --> E["evidence file<br/>+ structured report"]

    classDef gate stroke:#b45309,stroke-width:2px;
    classDef deny stroke:#b91c1c,stroke-width:2px;
    classDef ok stroke:#15803d,stroke-width:2px;
    class C,F,I gate
    class X,A deny
    class T,K,E ok
```

The model is on the far left and has the least power in the system. It cannot widen scope, cannot
run a shell, and cannot approve its own intrusive step.

---

## What it does

Three entry points, all scope-locked to one target:

- **`assess <target>`** (recommended): a staged, read-only assessment. It does not let the model
  decide anything. It scans, enumerates each service with the right read-only tool, looks each
  banner up against a small risk table, verifies the risky ones twice, checks Exploit-DB for leads,
  and writes a structured report.
- **`call <target> '<json>'`**: run one allowlisted tool, for scripting or testing.
- **`agent <target> "<goal>"`**: the free-form loop where the local model picks tools one at a
  time. Useful for learning; the scope lock and approval gate still apply to every call.

### How an assess runs

```mermaid
flowchart TB
    S["assess TARGET<br/>(single host, CIDR refused)"] --> P1["1 . service + version scan"]
    P1 --> P2["2 . full TCP sweep + UDP top 50 + OS"]
    P2 --> P3["3 . per-service read-only enum<br/>http, smb, ssh, tls, ..."]
    P3 --> P4{"4 . banner to risk<br/>reproduced twice?"}
    P4 -->|yes| V["VERIFIED finding"]
    P4 -->|no| U["listed as unverified"]
    V --> P5["5 . Exploit-DB leads + analyst notes"]
    U --> P5
    P5 --> R["report.md + evidence"]

    classDef gate stroke:#b45309,stroke-width:2px;
    classDef ok stroke:#15803d,stroke-width:2px;
    class P4 gate
    class V,R ok
```

Nothing in the assess path exploits anything. A finding means "indicated and reproducible," not
"proven exploitable," and the report says so.

---

## How it was reviewed

The harness was security-reviewed by three independent models, each given the full code and asked
to find scope bypasses, unsafe transport, and missing guardrails:

- **Google Gemini (via Antigravity)**
- **OpenAI Codex**
- **A local 30B code model** running on the same machine

Their findings drove real fixes: host extraction was rewritten so normal URLs are not mistaken for
off-scope hosts, the SSH transport was moved to a no-shell JSON pipe, the exec and file denylist was
widened to catch glued and bundled flags, the verify step was tightened to confirm the version and
not just the open port, and tool output is decoded safely so a stray byte cannot crash a run. A
`selftest.py` encodes the scope and safety cases as runnable checks.

---

## Setup

1. A lab you own: a Kali box with the tools (`nmap`, `ffuf`, `nikto`, `enum4linux-ng`, `smbclient`,
   `whatweb`, `ssh-audit`, `searchsploit`, and `hydra`/`wpscan` for the gated attacks), plus a
   practice target on the same host-only network.
2. Set your scope in `harness.py` (`SCOPE_NETS`). Never widen it past what you are authorized to test.
3. Point the harness at the lab box: copy `runner.txt.example` to `runner.txt` (git-ignored) with
   your SSH command, or set `KALI_RUNNER`. Use an SSH key via your SSH config or agent; do not put a
   key path in the repo.
4. Optional local model: `ollama create recon-tutor -f Modelfile.example` (any instruct model that
   fits your GPU works; edit the `FROM` line).
5. Optional OpenCode integration under `opencode/`: a locked-down agent that can call only these
   tools and cannot open its own shell.
6. Check the guardrails: `python selftest.py` (scope refusals, approval gates, and a byte-exact
   argument round-trip).

```bash
python harness.py assess 192.168.56.102
python harness.py call 192.168.56.102 '{"tool":"nmap","args":["-sV","192.168.56.102"]}'
```

---

## What it will not do, and what it cannot

- It will not run a shell, pick a target on its own, or reach a host outside scope.
- It will not run a login or password attack without a human approving that specific call.
- It is **not** an autonomous exploitation tool, and it is not meant to be one.

Honest limits:

- The brain is a local ~30B model. It reasons well below a frontier model and is there to teach and
  to summarize, not to replace an operator.
- Findings are banner-based. A patched service that still advertises an old version will read as a
  risk, and the report flags that.
- The scope lock matches targets by token. The recommended `assess` path is locked to one target, so
  exotic address encodings on the free-form path are a known edge and the design leans on the
  single-target lock plus the model only ever being handed one target.
- There is no network-level egress firewall on the lab box, by choice, because the lab needs
  internet for other practice. Scope is enforced in the harness.

---

## Files

| Path | What |
|---|---|
| `harness.py` | The harness: scope lock, allowlist, transport, verify, assess pipeline, report. |
| `selftest.py` | Runnable scope and safety checks. |
| `runbook.md` | Tool-to-task lookup the model follows. |
| `Modelfile.example` | The local tutor persona (bring your own base model). |
| `opencode/` | Optional OpenCode wiring: a locked-down agent and the three tool definitions. |

MIT. Use whatever is useful, on your own lab.
