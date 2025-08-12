proxy
=====

Python tool for scraping and checking HTTP proxies.

Features
--------

- Get HTTP proxies from multiple sources
- Country filter (e.g. BY, RU, UA, US)
- Option to include proxies with unknown country
- API: get all, flat list, random proxy

Usage
-----

Bash:

```bash
curl -fsSL https://raw.githubusercontent.com/xbrqc/proxy/master/proxy.sh | bash
```

Python:

```python
from proxy import Proxy
p = Proxy(country=["ru", "us"], unknown=True)
p.fetch()
print(p.get_flat())
```

Dependencies
------------

- Python >= 3.7
- requests
- beautifulsoup4