"""Keep the requested SSH reverse proxy and a local API forward alive."""
import os
import select
import socket
import socketserver
import threading
import time

import paramiko


def relay(channel, sock):
    try:
        while True:
            readable, _, _ = select.select([channel, sock], [], [], 30)
            for source in readable:
                data = source.recv(65536)
                if not data: return
                (sock if source is channel else channel).sendall(data)
    except (OSError, EOFError):
        pass
    finally:
        try:channel.close()
        except (OSError,EOFError):pass
        sock.close()


def main():
    c=paramiko.SSHClient();c.load_system_host_keys();c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(os.environ['ICT_SSH_HOST'],port=int(os.getenv('ICT_SSH_PORT','22')),
              username=os.getenv('ICT_SSH_USER','root'),password=os.environ['ICT_SSH_PASSWORD'],timeout=25)
    transport=c.get_transport();transport.set_keepalive(20)
    def reverse(channel, origin, server):
        try: sock=socket.create_connection(('127.0.0.1',7890),timeout=20)
        except OSError: channel.close();return
        threading.Thread(target=relay,args=(channel,sock),daemon=True).start()
    # Fail immediately if the requested reverse forward cannot be established.
    transport.request_port_forward('127.0.0.1',7890,handler=reverse)
    class Forward(socketserver.BaseRequestHandler):
        def handle(self):
            try: channel=transport.open_channel('direct-tcpip',('127.0.0.1',18081),self.client_address)
            except Exception:return
            relay(channel,self.request)
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address=True
        daemon_threads=True
    server=Server(('127.0.0.1',18081),Forward)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print('SSH ready: remote 7890 -> local proxy; local http://127.0.0.1:18081 -> remote API',flush=True)
    try:
        while transport.is_active():time.sleep(5)
    finally:server.shutdown();server.server_close();c.close()


if __name__=='__main__':
    while True:
        try: main()
        except KeyboardInterrupt: break
        except Exception as exc: print('SSH reconnect:',type(exc).__name__,flush=True)
        time.sleep(3)
