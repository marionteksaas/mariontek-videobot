# Read-only count of US businesses in the newest Overture Maps Places release (owner-approved 12/19/2026).
# Writes per-category counts (all / confidence >= 0.77, with email / website only) to out/; nothing else.
import json, os, re, urllib.request, duckdb

BUCKET = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com"
xml = urllib.request.urlopen(f"{BUCKET}/?list-type=2&prefix=release/&delimiter=/", timeout=60).read().decode()
releases = sorted(re.findall(r"<Prefix>release/([^<]+)/</Prefix>", xml))
release = releases[-1]
src = f"s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
print("release:", release, "| all releases:", releases[-4:])

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
cols = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}', hive_partitioning=1) LIMIT 0").fetchall()
schema = {c[0]: c[1] for c in cols}
print("columns:", json.dumps(schema)[:3000])

cat_exprs = []
if "categories" in schema: cat_exprs.append(("categories_primary", "categories.primary"))
if "taxonomy" in schema: cat_exprs.append(("taxonomy_primary", "taxonomy.primary"))
if "basic_category" in schema: cat_exprs.append(("basic_category", "basic_category"))
if not cat_exprs: raise SystemExit("no category column found")
cat_sel = ", ".join(f"{e} AS {n}" for n, e in cat_exprs)
cat_grp = ", ".join(n for n, _ in cat_exprs)

has_email = "(emails IS NOT NULL AND len(emails) > 0)"
has_site = "(websites IS NOT NULL AND len(websites) > 0)"
os.makedirs("out", exist_ok=True)
q = f"""
COPY (
  SELECT {cat_sel},
    count(*) AS places,
    count(*) FILTER (WHERE {has_email}) AS with_email,
    count(*) FILTER (WHERE NOT {has_email} AND {has_site}) AS website_only,
    count(*) FILTER (WHERE confidence >= 0.77) AS places_c77,
    count(*) FILTER (WHERE confidence >= 0.77 AND {has_email}) AS with_email_c77,
    count(*) FILTER (WHERE confidence >= 0.77 AND NOT {has_email} AND {has_site}) AS website_only_c77
  FROM read_parquet('{src}', hive_partitioning=1)
  WHERE bbox.xmin > -180 AND bbox.xmax < -64 AND bbox.ymin > 17 AND bbox.ymax < 72
    AND addresses[1].country = 'US'
  GROUP BY {cat_grp}
  ORDER BY places DESC
) TO 'out/overture_us_categories.csv' (HEADER, DELIMITER ',')
"""
con.execute(q)
tot = con.execute("SELECT sum(places), sum(with_email), sum(website_only), sum(places_c77), sum(with_email_c77), sum(website_only_c77) FROM 'out/overture_us_categories.csv'").fetchone()
json.dump({"release": release, "category_columns": [n for n, _ in cat_exprs],
           "us_totals": dict(zip(["places", "with_email", "website_only", "places_c77", "with_email_c77", "website_only_c77"], [int(x or 0) for x in tot]))},
          open("out/overture_us_summary.json", "w"), indent=2)
print(open("out/overture_us_summary.json").read())
