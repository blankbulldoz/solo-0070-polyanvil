import os
from polyanvil.web.server import create_server

if __name__ == '__main__':
    port = int(os.environ.get('POLYANVIL_PORT','8786'))
    with create_server(port) as server:
        print(f'系数砧 http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
