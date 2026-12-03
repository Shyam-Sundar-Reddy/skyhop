resource "google_service_account" "web_sa" {
  account_id   = "web-sa"
  display_name = "Web service account"
}

resource "google_compute_disk" "web_boot" {
  name = "web-1-boot"
  type = "pd-balanced"
  size = 50
  zone = "asia-south1-a"
}

resource "google_compute_instance" "web" {
  name         = "web-1"
  machine_type = "e2-medium"
  zone         = "asia-south1-a"

  boot_disk {
    source = google_compute_disk.web_boot.id
  }

  network_interface {
    subnetwork = google_compute_subnetwork.app.id
    access_config {
      nat_ip = google_compute_address.web_ip.address
    }
  }

  service_account {
    email  = google_service_account.web_sa.email
    scopes = ["cloud-platform"]
  }
}
