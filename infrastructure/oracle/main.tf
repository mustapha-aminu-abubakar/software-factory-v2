terraform {
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 7, < 11"
    }
  }
}

variable "region" { type = string }
variable "compartment_id" { type = string }
variable "public_key_path" { type = string }
variable "admin_ipv4" {
  type    = string
  default = null
  validation {
    condition     = var.admin_ipv4 == null || can(cidrnetmask("${var.admin_ipv4}/32"))
    error_message = "Supply a single IPv4 address or null to close public SSH."
  }
}
provider "oci" { region = var.region }

variable "hosts" {
  type = map(object({
    ad       = string
    shape    = string
    ocpus    = optional(number)
    ram_gb   = optional(number)
    disk_gb  = number
    image_id = optional(string)
  }))
  validation {
    condition = keys(var.hosts) == tolist(["apps", "sessions"]) && alltrue([for h in values(var.hosts) :
      h.shape == "VM.Standard.E2.1.Micro" ? (h.ocpus == null && h.ram_gb == null) :
      (contains(["VM.Standard.A1.Flex", "VM.Standard.E4.Flex", "VM.Standard.E5.Flex"], h.shape) && h.ocpus != null && h.ram_gb != null)
    ])
    error_message = "Define apps and sessions. A1/E4/E5 Flex require ocpus and ram_gb. Omit both for E2.1.Micro."
  }
}
locals {
  arch  = { for k, h in var.hosts : k => h.shape == "VM.Standard.A1.Flex" ? "arm64" : "amd64" }
  cidrs = { sessions = "10.82.1.0/24", apps = "10.82.2.0/24" }
}

resource "oci_core_vcn" "factory" {
  compartment_id = var.compartment_id
  cidr_blocks    = ["10.82.0.0/16"]
  display_name   = "factory"
}
resource "oci_core_internet_gateway" "public" {
  compartment_id = var.compartment_id
  vcn_id         = oci_core_vcn.factory.id
}
resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_id
  vcn_id         = oci_core_vcn.factory.id
  route_rules {
    destination       = "0.0.0.0/0"
    network_entity_id = oci_core_internet_gateway.public.id
  }
}
resource "oci_core_security_list" "host" {
  for_each       = var.hosts
  compartment_id = var.compartment_id
  vcn_id         = oci_core_vcn.factory.id
  egress_security_rules {
    protocol    = "all"
    destination = "0.0.0.0/0"
  }
  dynamic "ingress_security_rules" {
    for_each = concat(each.key == "apps" ? [80, 443] : [], var.admin_ipv4 == null ? [] : [22])
    content {
      protocol = "6"
      source   = ingress_security_rules.value == 22 ? "${var.admin_ipv4}/32" : "0.0.0.0/0"
      tcp_options {
        min = ingress_security_rules.value
        max = ingress_security_rules.value
      }
    }
  }
}
resource "oci_core_subnet" "host" {
  for_each          = var.hosts
  compartment_id    = var.compartment_id
  vcn_id            = oci_core_vcn.factory.id
  cidr_block        = local.cidrs[each.key]
  route_table_id    = oci_core_route_table.public.id
  security_list_ids = [oci_core_security_list.host[each.key].id]
}
data "oci_core_images" "ubuntu" {
  for_each                 = var.hosts
  compartment_id           = var.compartment_id
  shape                    = each.value.shape
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}
resource "oci_core_instance" "host" {
  for_each            = var.hosts
  compartment_id      = var.compartment_id
  availability_domain = each.value.ad
  display_name        = "factory-${each.key}"
  shape               = each.value.shape
  dynamic "shape_config" {
    for_each = each.value.ocpus == null ? [] : [each.value]
    content {
      ocpus         = shape_config.value.ocpus
      memory_in_gbs = shape_config.value.ram_gb
    }
  }
  create_vnic_details {
    subnet_id        = oci_core_subnet.host[each.key].id
    assign_public_ip = true
  }
  metadata = { ssh_authorized_keys = trimspace(file(pathexpand(var.public_key_path))) }
  source_details {
    source_type             = "image"
    source_id               = each.value.image_id != null ? each.value.image_id : data.oci_core_images.ubuntu[each.key].images[0].id
    boot_volume_size_in_gbs = each.value.disk_gb
  }
  lifecycle {
    prevent_destroy = true
  }
}
output "image_ids" {
  value = { for k, v in oci_core_instance.host : k => v.source_details[0].source_id }
}
output "inventory" {
  value = join("\n", [for k, v in oci_core_instance.host : "[${k}]\n${k}_vm ansible_host=${v.public_ip} ansible_user=ubuntu expected_arch=${local.arch[k]}\n"])
}
