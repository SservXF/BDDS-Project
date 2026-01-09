
```bash
sudo -i -u postgres psql

\c transport_idf

sudo -u postgres psql -d transport_idf -f postgres/create-table.sql
sudo -u postgres psql -d transport_idf -f postgres/insert-stop.sql
sudo -u postgres psql -d transport_idf -f postgres/insert-connection.sql


sudo -u postgres psql -d transport_idf -f postgres/pcc-node-Bagneux-La-Defense.sql
sudo -u postgres psql -d transport_idf -f postgres/pcc-node-trail-Bagneux-La-Defense.sql
sudo -u postgres psql -d transport_idf -f postgres/chemin-cond-Bagneux-La-Defense.sql
sudo -u postgres psql -d transport_idf -f postgres/chemin-entre-Bagneux-La-Defense.sql
sudo -u postgres psql -d transport_idf -f postgres/pcc-time-Bagneux-La-Defense.sql

```