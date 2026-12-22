mock_provider "oci" {}
variables {
  region          = "us-ashburn-1"
  compartment_id  = "test"
  public_key_path = "main.tf"
  hosts = {
    sessions = { ad = "test", shape = "VM.Standard.E2.1.Micro", disk_gb = 80, image_id = "test" }
    apps     = { ad = "test", shape = "VM.Standard.A1.Flex", disk_gb = 100, ocpus = 2, ram_gb = 8, image_id = "test" }
  }
}
run "mixed" {
  command = plan
  assert {
    condition     = local.arch.sessions == "amd64" && local.arch.apps == "arm64"
    error_message = "Unexpected architecture mapping."
  }
}
run "reverse" {
  command = plan
  variables {
    admin_ipv4 = "192.0.2.10"
    hosts = {
      sessions = { ad = "test", shape = "VM.Standard.A1.Flex", disk_gb = 80, ocpus = 1, ram_gb = 4, image_id = "test" }
      apps     = { ad = "test", shape = "VM.Standard.E5.Flex", disk_gb = 100, ocpus = 2, ram_gb = 8, image_id = "test" }
    }
  }
  assert {
    condition     = local.arch.sessions == "arm64" && local.arch.apps == "amd64"
    error_message = "Unexpected reverse mapping."
  }
}
