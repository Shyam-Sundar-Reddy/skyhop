resource "google_storage_bucket" "assets" {
  name          = "skyhop-fixture-assets"
  location      = "ASIA-SOUTH1"
  storage_class = "STANDARD"
}
