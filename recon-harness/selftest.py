import harness as h, json, pathlib
h.FORBIDDEN = ("/secret",)  # demo; in real use set the KALI_FORBIDDEN env var
eng = h.new_engagement("127.0.0.1")
def t(name, call, **k):
    r = h.run_tool(call, eng, **k); print(name, "->", r["status"], r.get("reason", r.get("output","")[:40].strip()))
t("echo ok", {"tool":"echo","args":["hello"]})
t("id ok", {"tool":"id","args":[]})
t("off-scope ip", {"tool":"nmap","args":["-sV","8.8.8.8"]})
t("off-scope host", {"tool":"nmap","args":["scanme.nmap.org"]})
t("userinfo trick", {"tool":"curl","args":["http://192.168.56.5@evil.com/"]})
t("suffix trick", {"tool":"nmap","args":["192.168.56.1.evil.com"]})
t("cidr too wide", {"tool":"nmap","args":["192.168.0.0/16"]})
t("in-scope cidr", {"tool":"nmap","args":["192.168.56.0/24","-sn"]}) 
t("no target", {"tool":"nmap","args":["-sV"]})
t("bad tool", {"tool":"rm","args":["-rf","x"]})
t("metachar", {"tool":"echo","args":["a;b"]})
t("private path", {"tool":"echo","args":["/secret/x"]})
t("hydra needs confirm", {"tool":"hydra","args":["-L","users.txt","-P","rockyou.txt","ssh://192.168.56.101"]})
t("hydra off-scope", {"tool":"hydra","args":["-L","users.txt","-P","rockyou.txt","ssh://1.2.3.4"]})
try: h.new_engagement("8.8.8.8")
except h.Refused as e: print("engagement off-scope ->", e)
f = h.log_finding(eng, "echo works", {"tool":"echo","args":["marker42"]}, "marker42"); print("finding verified:", f.get("verified", f.get("status")))
f = h.log_finding(eng, "false claim", {"tool":"echo","args":["marker42"]}, "nope"); print("false claim verified:", f.get("verified", f.get("status")))
print(h.extract_json('x {"tool":"echo","args":["a"]} y'))

print("\n-- drift guard: check() accepts canonical runbook recon commands (no execution) --")
canon = [("nmap", ["-sV", "192.168.56.102"]),
         ("nmap", ["--script", "ssl-cert,ssl-enum-ciphers", "-p", "443", "192.168.56.102"]),
         ("whatweb", ["--no-errors", "-a", "1", "http://192.168.56.102:80"]),
         ("ssh-audit", ["-p", "22", "192.168.56.102"]),
         ("ffuf", ["-u", "http://192.168.56.102/FUZZ", "-w", "/usr/share/wordlists/dirb/common.txt"]),
         ("enum4linux-ng", ["-A", "192.168.56.102"])]
for tool, args in canon:
    try:
        h.check({"tool": tool, "args": args}); print(f"  {tool}: OK")
    except h.Refused as e:
        print(f"  {tool}: REFUSED (runbook/harness drift!) -> {e}")
try:
    h.check({"tool": "searchsploit", "args": ["vsftpd", "2.3.4"]}); print("  searchsploit offline: OK")
except h.Refused as e:
    print(f"  searchsploit offline: REFUSED (bug!) -> {e}")
for tool, args in [("hydra", ["ssh://192.168.56.102"]), ("wpscan", ["--url", "http://192.168.56.102"])]:
    r = h.run_tool({"tool": tool, "args": args}, eng, lock="192.168.56.102")
    print(f"  {tool} gate -> {r['status']} (expect needs_confirm)")

if h.RUNNER and h.Path(h.RUNNER[0]).stem.lower() == "ssh":
    print("\n-- real-ssh arg fidelity (echo round-trip; the chars that broke live) --")
    probe = "a&b %x <y> ^z 'q' \"d\" 2.3.4 e=f:/g"
    r = h.run_tool({"tool": "echo", "args": [probe]}, eng)
    got = (r.get("output", "") or "").rstrip("\n")
    print("  sent:", repr(probe)); print("  got :", repr(got)); print("  BYTE-EXACT:", got == probe)

print((eng/"report.md").read_text()[:400])
