.PHONY: init test
init: .env

.env:
	@set -e; umask 077; \
	db=$$(openssl rand -hex 32); \
	jwt=$$(openssl rand -hex 32); \
	s3=$$(openssl rand -hex 32); \
	sed -e "s/^POSTGRES_PASSWORD=GENERATE/POSTGRES_PASSWORD=$$db/" \
	    -e "s/^JWT_SECRET=GENERATE/JWT_SECRET=$$jwt/" \
	    -e "s/^S3_SECRET_KEY=GENERATE/S3_SECRET_KEY=$$s3/" \
	    .env.example > .env.tmp; \
	mv .env.tmp .env

test:
	docker compose run --build --rm tests
