import random
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup as BS
from requests.adapters import HTTPAdapter

try:
    from urllib3.util.retry import Retry
except Exception:
    Retry = None


def load_user_agents():
    url = "https://gist.githubusercontent.com/xbrqc/794100872048496b09f0d5e0bf677d91/raw/59b388be672786f12dad734765e263fd3c105f95/uagents.txt"
    try:
        r = requests.get(url, timeout=5)
        if r.status_code == 200:
            agents = [ln.strip() for ln in r.text.splitlines() if ln.strip()]
            if agents:
                return agents
    except requests.RequestException:
        pass

    return [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ]


UA_LIST = load_user_agents()


def check_proxy(
    ip, port, login=None, password=None, *, session=None, ip_user=None, timeout=5
):
    chk = "http://icanhazip.com/"
    headers = {"User-Agent": random.choice(UA_LIST)}
    getter = (session or requests).get
    try:
        if ip_user is None:
            ip_user = getter(chk, headers=headers, timeout=timeout).text
    except requests.RequestException:
        return False

    candidates = (
        [
            {
                "http": f"http://{login}:{password}@{ip}:{port}",
                "https": f"http://{login}:{password}@{ip}:{port}",
            },
            {"http": f"http://{login}:{password}@{ip}:{port}"},
        ]
        if login and password
        else [{"http": f"http://{ip}:{port}"}]
    )

    for proxies in candidates:
        try:
            resp = getter(chk, headers=headers, proxies=proxies, timeout=timeout)
            if resp.status_code == 200 and ip_user not in resp.text:
                return proxies
        except requests.RequestException:
            continue
    return False


class Proxy:
    def __init__(self, country=["ru", "by", "ua", "us"], unknown=False, timeout=15):
        if not country:
            raise ValueError("Не указаны страны")
        allowed = {"ru", "by", "ua", "us"}
        invalid = [c for c in country if c not in allowed]
        if invalid:
            raise ValueError(f"{', '.join(invalid)} - неизвестная страна")
        if not isinstance(unknown, bool):
            raise ValueError("Неизвестный параметр для unknown")
        try:
            timeout = int(timeout)
        except Exception:
            raise ValueError("Параметр timeout возможно указан как строка")
        if not 10 <= timeout <= 15:
            raise ValueError("timeout не может быть меньше 10 или больше 15 секунд")
        self.unknown = unknown
        self.country = country
        self.timeout = timeout
        self.proxies = {}
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update({"User-Agent": random.choice(UA_LIST)})
        adapter_kwargs = {"pool_connections": 128, "pool_maxsize": 128}
        if Retry is not None:
            retries = Retry(
                total=2, backoff_factor=0.1, status_forcelist=[429, 500, 502, 503, 504]
            )
            adapter = HTTPAdapter(max_retries=retries, **adapter_kwargs)
        else:
            adapter = HTTPAdapter(**adapter_kwargs)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    def get_all(self):
        return self.proxies

    def get_flat(self):
        return [p for v in self.proxies.values() for p in v]

    def get_random(self, country=None, remove=False):
        if (
            country is not None
            and country not in self.country
            and country not in self.proxies
        ):
            return None
        if not self.proxies:
            return None
        keys = (
            list(self.proxies)
            if country is None
            else ([country] if country in self.proxies else [])
        )
        if not keys:
            return None
        key = random.choice(keys)
        if not self.proxies.get(key):
            return None
        proxy = random.choice(self.proxies[key])
        if remove:
            try:
                self.proxies[key].remove(proxy)
            except ValueError:
                pass
        return proxy

    def count(self):
        return {k: len(v) for k, v in self.proxies.items()}

    def flatten(self):
        return {"all": self.get_flat()} if self.proxies else False

    def pick(self, country=None, consume=False):
        return self.get_random(country=country, remove=consume)

    def verify(self):
        if not self.proxies:
            return
        verified = {}

        try:
            ip_user = self.session.get(
                "http://icanhazip.com/", timeout=self.timeout
            ).text
        except requests.RequestException:
            ip_user = None

        def check_and_store(country, ip, port):
            res = check_proxy(
                ip,
                port,
                session=self.session,
                ip_user=ip_user,
                timeout=self.timeout,
            )
            if res is not False:
                verified.setdefault(country, []).append(
                    {"ip": ip, "port": port, "format": res}
                )

        total = sum(len(v) for v in self.proxies.values()) or 1
        max_workers = min(128, max(8, total))
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = []
            for country, items in self.proxies.items():
                for proxy in items:
                    futures.append(
                        ex.submit(check_and_store, country, proxy["ip"], proxy["port"])
                    )
            for _ in as_completed(futures):
                pass
        self.proxies = dict(verified)

    def fetch(self):
        by_country = {}
        unknowns = set()

        def add(country, ip, port):
            if ip and port and country in self.country:
                by_country.setdefault(country, set()).add((ip, str(port)))

        results_ct = []
        results_unk = []

        def fetch_geonode_pages():
            out = []
            try:
                url_tpl = "https://proxylist.geonode.com/api/proxy-list?limit=50&page={}&sort_by=lastChecked&sort_type=desc&speed=medium&protocols=http%2Chttps"
                r = self.session.get(url_tpl.format(1), timeout=self.timeout)
                if r.status_code == 200:
                    pages = max(1, (int(r.json().get("total", 0)) + 49) // 50)

                    def fetch_page(i):
                        return self.session.get(url_tpl.format(i), timeout=self.timeout)

                    with ThreadPoolExecutor(max_workers=min(32, pages)) as ex2:
                        futs = [ex2.submit(fetch_page, i) for i in range(1, pages + 1)]
                        for f in as_completed(futs):
                            try:
                                resp = f.result()
                                if getattr(resp, "status_code", 0) == 200:
                                    for item in resp.json().get("data", []):
                                        out.append(
                                            (
                                                str(item.get("country", "")).lower(),
                                                item.get("ip"),
                                                item.get("port"),
                                            )
                                        )
                            except Exception:
                                continue
            except requests.RequestException:
                pass
            return out

        def fetch_hidemy(country):
            out = []
            try:
                resp = self.session.get(
                    f"https://hidemy.name/ru/proxy-list/?country={country.upper()}&type=hs#list",
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    html = BS(resp.content, "html.parser")
                    tbody = html.select_one("div.table_block tbody")
                    if tbody:
                        for row in tbody.find_all("tr"):
                            cols = [
                                c.get_text(strip=True).replace(" ", "")
                                for c in row.find_all("td")
                            ]
                            if len(cols) >= 2:
                                out.append((country, cols[0], cols[1]))
            except requests.RequestException:
                pass
            return out

        def fetch_sslproxies():
            out = []
            try:
                resp = self.session.get(
                    "https://www.sslproxies.org", timeout=self.timeout
                )
                if resp.status_code == 200:
                    html = BS(resp.content, "html.parser")
                    tbody = html.select_one("div.table-responsive.fpl-list tbody")
                    if tbody:
                        for row in tbody.find_all("tr"):
                            cols = [c.get_text(strip=True) for c in row.find_all("td")]
                            if len(cols) >= 3:
                                out.append((cols[2].lower(), cols[0], cols[1]))
            except requests.RequestException:
                pass
            return out

        def fetch_text_list(url):
            out = []
            try:
                resp = self.session.get(url, timeout=self.timeout)
                if resp.status_code == 200:
                    for line in resp.text.splitlines():
                        line = line.strip().replace("\r", "")
                        if not line or "/" in line:
                            continue
                        try:
                            ip, port = line.split(":", 1)
                            out.append((ip, str(port)))
                        except ValueError:
                            continue
            except requests.RequestException:
                pass
            return out

        with ThreadPoolExecutor(max_workers=16) as ex:
            futs = []
            futs.append(ex.submit(fetch_geonode_pages))
            futs.append(ex.submit(fetch_sslproxies))
            for country in self.country:
                futs.append(ex.submit(fetch_hidemy, country))
            if self.unknown:
                futs.append(
                    ex.submit(
                        fetch_text_list,
                        "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=all&ssl=all&anonymity=all",
                    )
                )
                futs.append(
                    ex.submit(
                        fetch_text_list,
                        "https://www.proxy-list.download/api/v1/get?type=http",
                    )
                )
                futs.append(
                    ex.submit(
                        fetch_text_list,
                        "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
                    )
                )
            for f in as_completed(futs):
                try:
                    data = f.result()
                    if not data:
                        continue
                    if isinstance(data[0], tuple) and len(data[0]) == 3:
                        results_ct.extend(data)
                    elif isinstance(data[0], tuple) and len(data[0]) == 2:
                        results_unk.extend(data)
                except Exception:
                    continue

        for country, ip, port in results_ct:
            add(country, ip, port)
        for ip, port in results_unk:
            unknowns.add((ip, port))

        final = {}
        for country, items in by_country.items():
            final[country] = [{"ip": ip, "port": port} for (ip, port) in items]
        if self.unknown and unknowns:
            final["unk"] = [{"ip": ip, "port": port} for (ip, port) in unknowns]
        self.proxies = final
