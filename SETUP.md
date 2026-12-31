# From a new Oracle tenancy to two configured machines

Install OpenTofu, Ansible Core and just on the laptop. Configure OCI API credentials via the local OCI config outside Git. Use an SSH agent with the corresponding private key. The operator needs permission to inspect platform images and manage networking, instances and boot volumes in the target compartment. This setup creates a new IPv4 VCN and two subnets. Import existing resources separately before managing them. Applying this project does not adopt existing VMs.

1. Copy `infrastructure/oracle/terraform.tfvars.example` to `infrastructure/oracle/terraform.tfvars`. Replace the region, compartment, availability domains, public key path and single bootstrap IPv4 address. Confirm unused tenancy allowances and shape availability. The sample tests a small x86 session host and an ARM app host. It does not enforce a spending cap.
2. Run `just init`, `just check` and `just plan`. Inspect both shapes, images, storage and ingress. Run `just provision` and approve the displayed plan only after checking it. Keep the local state and backups encrypted and backed up outside Git.
3. Copy each output image OCID into the matching host's optional `image_id` field to pin the selected Ubuntu image. Run `just plan` again. Without pins, a new platform image can trigger a blocked replacement.
4. Run `just inventory`, inspect inventory.generated.ini and copy it to hosts.ini for first setup. Verify both SSH host keys through the cloud console and connect once. Run `just legacy-configure`. Follow RUNBOOK.md from “Enroll and connect”. Use the private addresses in hosts.ini after enrollment. Then run `just legacy-verify`. The generated inventory always uses public IPs and never overwrites hosts.ini. For the P1 `factory.yml` development-server workflow, use `just configure [selection]` and `just verify [selection]` instead.
5. After testing fresh private SSH sessions, set admin_ipv4 to null, review the plan and apply via just provision. Verify private access again. The app subnet keeps 80/443 open. No Coolify API credentials enter OpenTofu.

## Choosing a CPU per machine

| OCI shape | Ansible expected_arch | Sizing |
|---|---|---|
| VM.Standard.A1.Flex | arm64 | Set ocpus and ram_gb |
| VM.Standard.E2.1.Micro | amd64 | Omit both |
| VM.Standard.E4.Flex or VM.Standard.E5.Flex | amd64 | Set both, budget for paid compute |

Select the shape independently in each host block. OCI filters Ubuntu 24.04 images by shape. Remove an old image pin when selecting a new architecture for a fresh machine. Ansible checks the actual CPU before installing packages. For another vendor, supply an equivalent inventory with expected_arch per machine and replace the OCI provisioning module. The Ubuntu playbook remains reusable.

Treat a CPU family change as migration. The configuration blocks planned instance destruction while the resource remains declared. Provision a fresh target separately, verify provider CLIs and container images on the target architecture, restore data from tested backups, validate the application, then switch traffic. Keep the original until rollback is no longer needed. Temporary overlap may exceed free capacity. Rebuild native dependencies and container images for the new CPU.

[Oracle image filters](https://docs.oracle.com/en-us/iaas/tools/terraform-provider-oci/latest/docs/d/core_images.html) · [Oracle instance options](https://docs.oracle.com/en-us/iaas/tools/terraform-provider-oci/latest/docs/r/core_instance.html)
