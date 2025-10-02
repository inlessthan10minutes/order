find . -name '._*' -delete 
rm -f order.db
 docker compose down
docker compose up --build -d
