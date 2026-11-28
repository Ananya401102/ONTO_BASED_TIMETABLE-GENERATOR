import urllib.request

for path in ['/api', '/api/teacher', '/api/auth/forgot-password']:
    try:
        with urllib.request.urlopen('http://127.0.0.1:5000' + path, timeout=5) as response:
            print(path, response.status, response.read().decode('utf-8'))
    except Exception as exc:
        print(path, 'ERROR', exc)
