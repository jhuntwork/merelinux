# System CA bundle ownership

The `ca-certs` package supplies the distro CA bundle at
`/usr/share/mere/ca-bundle.pem`. The active system generation selects its
contents, so package upgrades and rollbacks change the bundle without writing
to `/etc`.

Mere 0.25.0 and later activate these defaults as relative symlinks to that
bundle:

| Standard path | Relative target |
| --- | --- |
| `/etc/ssl/cert.pem` | `../../usr/share/mere/ca-bundle.pem` |
| `/etc/ssl/ca-certs.pem` | `../../usr/share/mere/ca-bundle.pem` |
| `/etc/ssl/certs/ca-certificates.crt` | `../../../usr/share/mere/ca-bundle.pem` |

Applications continue to use their standard `/etc/ssl` paths. Mere only seeds
an unoccupied path. Existing files and symlinks, including dangling links, are
left alone. An administrator can replace a link with a different bundle; that
file or link remains independent of package upgrades. If a default is deleted,
Mere can recreate it on activation while `ca-certs` is in the system profile.

The default symlinks refer to the stable `/usr/share` path, not to a specific
store object. Garbage collection of older package generations therefore does
not break them. If the active generation does not provide `ca-certs`, the links
can be dangling; Mere does not remove existing `/etc` entries on uninstall.
