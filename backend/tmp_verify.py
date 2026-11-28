from app import create_app

app = create_app()
client = app.test_client()
response = client.post('/api/auth/forgot-password', data='{"email":"test@example.com"}', content_type='application/json')
print(response.status_code)
print(response.get_data(as_text=True))
