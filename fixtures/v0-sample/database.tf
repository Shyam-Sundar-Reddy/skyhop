resource "google_sql_database_instance" "primary" {
  name              = "app-db"
  database_version  = "POSTGRES_15"
  region            = "asia-south1"

  settings {
    tier = "db-custom-2-7680"
  }
}
