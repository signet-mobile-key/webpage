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
	@if [ -d _site/assets ] && [ -f _site/firmware/manifest.json ] && [ -f _site/vendor/esp-web-tools/dist/web/install-button.js ]; then \
		python3 scripts/check_site.py _site --config config/releases.json; \
	else \
		echo "Site checker skipped: generated _site artifacts are not present; run 'make site' (local) or 'make site-ci' (CI) first."; \
	fi
