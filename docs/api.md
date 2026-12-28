# The API

Scripts can do what the website does. They use the API with the token in `~/.config/launchpad/api-header` (a file with one line, `Authorization: Bearer <token>`). Its description, in OpenAPI format, is at http://launchpad.localhost/api/openapi.json.

Create a service. The answer is a run, which shows every step:

```bash
curl -H @$HOME/.config/launchpad/api-header -H 'Content-Type: application/json' -d '{"name": "hello", "template": "python-api"}' http://launchpad.localhost/api/services
```

Follow it:

```bash
curl -s -H @$HOME/.config/launchpad/api-header http://launchpad.localhost/api/services/hello
```

See what deleting it would do. The delete itself is the same address without `/deletion`, with `-X DELETE` and `{"confirm": "hello"}`:

```bash
curl -s -H @$HOME/.config/launchpad/api-header http://launchpad.localhost/api/services/hello/deletion
```
