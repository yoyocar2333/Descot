!wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O cloudflared && chmod +x cloudflared
!nohup jupyter server --ServerApp.allow_origin='*' --ServerApp.ip=0.0.0.0 --ServerApp.token='colab123' --ServerApp.disable_check_xsrf=True --port=8888 > jupyter.log 2>&1 &
!sleep 3 && ./cloudflared tunnel --url http://localhost:8888
