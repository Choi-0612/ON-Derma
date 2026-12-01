def test_experiment_cookies_never_replace_or_delete_original_cookies(client):
    client.cookies.set('on_derma_guest', 'original-guest')
    client.cookies.set('on_derma_auth', 'original-auth')
    response = client.post('/api/sessions')
    assert response.status_code == 201
    assert 'on_derma_gemma_guest' in response.cookies
    assert 'on_derma_guest=' not in response.headers['set-cookie']
    client.post('/api/auth/register', json={
        'email':'gemma@example.test', 'password':'experiment-password', 'name':'Gemma',
    })
    assert client.cookies.get('on_derma_gemma_auth')
    response = client.post('/api/auth/logout')
    assert 'on_derma_auth=' not in response.headers['set-cookie']
    assert client.cookies.get('on_derma_guest') == 'original-guest'
    assert client.cookies.get('on_derma_auth') == 'original-auth'
