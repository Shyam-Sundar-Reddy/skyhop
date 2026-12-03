resource "google_dns_managed_zone" "app" {
  name     = "app-zone"
  dns_name = "app.example.com."
}
