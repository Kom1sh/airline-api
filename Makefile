.PHONY: init test
init: .env
.env:
	@umask 077; awk '/=GENERATE$$/{ "openssl rand -hex 32" | getline secret; close("openssl rand -hex 32"); if(length(secret)!=64) exit 1; sub(/GENERATE$$/,secret) } { print }' .env.example > .env.tmp && mv .env.tmp .env
test:
	docker compose run --build --rm tests
