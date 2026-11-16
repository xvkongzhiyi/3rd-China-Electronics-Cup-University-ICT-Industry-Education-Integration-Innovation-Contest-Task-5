"""Project-scoped SSH/SFTP helper. Password is read from the environment only."""
import argparse
import os
import shlex
import sys
import time
from pathlib import Path

import paramiko


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["exec", "python", "upload", "download", "sync"])
    p.add_argument("source")
    p.add_argument("destination", nargs="?")
    args = p.parse_args()
    client = paramiko.SSHClient()
    client.load_system_host_keys()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(os.environ["ICT_SSH_HOST"], port=int(os.getenv("ICT_SSH_PORT", "22")),
                   username=os.getenv("ICT_SSH_USER", "root"), password=os.environ["ICT_SSH_PASSWORD"], timeout=25)
    client.get_transport().set_keepalive(20)
    try:
        if args.action in {"exec", "python"}:
            command = args.source if args.action == "exec" else "python3 -"
            stdin, stdout, stderr = client.exec_command(command)
            if args.action == "python":
                stdin.write(Path(args.source).read_text(encoding="utf-8"))
            stdin.channel.shutdown_write()
            channel = stdout.channel
            while True:
                if channel.recv_ready():
                    sys.stdout.write(channel.recv(65536).decode("utf-8", "replace"));sys.stdout.flush()
                if channel.recv_stderr_ready():
                    sys.stderr.write(channel.recv_stderr(65536).decode("utf-8", "replace"));sys.stderr.flush()
                if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
                    break
                time.sleep(.05)
            sys.exit(channel.recv_exit_status())
        sftp = client.open_sftp()

        def mkdirs(path):
            parts = path.split("/")
            for i in range(2, len(parts) + 1):
                part = "/".join(parts[:i])
                try: sftp.mkdir(part)
                except OSError: pass

        if args.action == "upload":
            mkdirs(str(Path(args.destination).parent).replace("\\", "/"))
            started = time.monotonic(); last = [0.]
            def progress(done, total):
                if time.monotonic() - last[0] > 15 or done == total:
                    last[0] = time.monotonic()
                    print(f"transfer {done}/{total} bytes ({done/max(total,1):.1%}), {done/max(time.monotonic()-started,.1)/1e6:.1f} MB/s", flush=True)
            sftp.put(args.source, args.destination + ".uploading", callback=progress)
            sftp.posix_rename(args.destination + ".uploading", args.destination)
        elif args.action == "download":
            Path(args.destination).parent.mkdir(parents=True, exist_ok=True)
            sftp.get(args.source, args.destination)
        else:
            root = Path(args.source).resolve(); count = 0
            for f in root.rglob("*"):
                if not f.is_file(): continue
                relative = f.relative_to(root)
                if any(x in {".git", ".venv", ".runtime", ".private", ".tools", "data", "node_modules", "__pycache__", ".pytest_cache", "artifacts"} or x.endswith(".egg-info") for x in relative.parts): continue
                if f.name=='.env' or f.name.startswith('.env.') and f.name!='.env.example':continue
                remote = args.destination.rstrip("/") + "/" + relative.as_posix()
                mkdirs(remote.rsplit("/", 1)[0]);sftp.put(str(f), remote);count += 1
            print(f"synced {count} files")
    finally:
        client.close()


if __name__ == "__main__":
    main()
