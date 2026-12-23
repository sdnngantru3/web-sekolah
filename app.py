import os
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading

def jalankan_mcp():
    subprocess.run(["python", "mcp_pipe.py", "jembatan_mcp.py"])

# Jalankan mcp_pipe.py di background
threading.Thread(target=jalankan_mcp, daemon=True).start()

# Web server mini supaya Render (Free Tier) tetap mendeteksi port aktif
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Xiaozhi MCP Server SD Negeri 3 Ngantru Aktif!")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"Health server berjalan di port {port}")
    server.serve_forever()