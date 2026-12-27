.PHONY: site site-ci check check-site test validate-config

site:
	bash scripts/site_build.sh --mode local

site-ci:
	bash scripts/site_build.sh --mode ci

test: validate-config
	python3 scripts/test_check_site.py -q
	python3 scripts/test_site_artifacts.py -q

validate-config:
	python3 scripts/site_artifacts.py validate-config config/releases.json

check-site:
	python3 scripts/check_site.py

check: test
	@if [ -d assets ] && [ -f firmware/manifest.json ] && [ -f vendor/esp-web-tools/dist/web/install-button.js ]; then \
		python3 scripts/check_site.py; \
	else \
		echo "Site checker skipped: generated assets/firmware/vendor artifacts are not present; run 'make site' (local) or 'make site-ci' (CI) first."; \
	fi
