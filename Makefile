.PHONY: site check

site:
	bash scripts/site_build.sh

check:
	python3 scripts/check_site.py
	python3 scripts/test_check_site.py -q
