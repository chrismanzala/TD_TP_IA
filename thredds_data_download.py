"""Telechargement generique depuis un THREDDS protege (identifiant / mot de passe).

pip install siphon requests

Exemples :
  python thredds_download.py --var tas --exp historical:1991-2000 ssp370:2021-2032
  python thredds_download.py --var pr rsds --exp ssp585:2041-2060 --dry-run
  python thredds_download.py --var tas --exp historical:1985-2014 \
      --catalog https://energylab.univ-reunion.fr/thredds/catalog/BRIO/catalog.xml

Identifiants : variables d'environnement THREDDS_USER / THREDDS_PASS,
sinon ils sont demandes au lancement.
"""
import argparse, getpass, os, re
from siphon.catalog import TDSCatalog
from siphon.http_util import session_manager

BASE = "https://energylab.univ-reunion.fr/thredds/catalog"
DEFAULT_CATALOGS = [f"{BASE}/BRIO/catalog.xml", f"{BASE}/LIGHTEN-IO/catalog.xml"]


def parse_exp(s):
    """'ssp370:2021-2032' -> ('ssp370', 2021, 2032)"""
    exp, yrs = s.split(":")
    y0, y1 = map(int, yrs.split("-"))
    return exp, y0, y1


def file_years(name):
    m = re.search(r"_(\d{4})\d*-(\d{4})\d*\.nc$", name)
    return (int(m[1]), int(m[2])) if m else None


def walk(cat):
    yield from cat.datasets.values()
    for ref in cat.catalog_refs.values():
        yield from walk(ref.follow())


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--var", nargs="+", required=True, help="ex. tas pr rsds")
    ap.add_argument("--exp", nargs="+", required=True, type=parse_exp,
                    help="experience:debut-fin, ex. historical:1991-2000")
    ap.add_argument("--catalog", nargs="+", default=DEFAULT_CATALOGS)
    ap.add_argument("--out", default="data")
    ap.add_argument("--dry-run", action="store_true", help="lister sans telecharger")
    a = ap.parse_args()

    user = os.environ.get("THREDDS_USER") or input("Identifiant : ")
    pwd = os.environ.get("THREDDS_PASS") or getpass.getpass("Mot de passe : ")
    session_manager.set_session_options(auth=(user, pwd))
    session = session_manager.create_session()

    for url in a.catalog:
        for ds in walk(TDSCatalog(url)):
            name, path, yr = ds.name, ds.url_path or "", file_years(ds.name)
            var = next((v for v in a.var if name.startswith(f"{v}_")), None)
            if not var or not yr:
                continue
            for exp, y0, y1 in a.exp:
                if exp not in path or yr[0] > y1 or yr[1] < y0:
                    continue
                dest = os.path.join(a.out, var, exp, name)
                print(("[liste] " if a.dry_run else "-> ") + path)
                if a.dry_run or os.path.exists(dest):
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with session.get(ds.access_urls["HTTPServer"], stream=True) as r:
                    r.raise_for_status()
                    with open(dest + ".part", "wb") as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                os.replace(dest + ".part", dest)


if __name__ == "__main__":
    main()
