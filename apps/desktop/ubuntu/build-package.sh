#!/usr/bin/env bash
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
app=$(dirname -- "$here")
target=$(realpath -m -- "${1:?Supply the output .deb path}")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
package=canonflow-engineering-playbook-desktop
payload="$stage/usr/lib/$package"

install -d "$stage/DEBIAN" "$stage/etc/apparmor.d" "$stage/usr/bin" \
    "$stage/usr/share/applications" "$stage/usr/share/doc/$package" "$payload/domain"
install -m 0644 "$app/app.py" "$app/urls.py" "$payload/"
install -m 0644 "$app/domain/"*.py "$payload/domain/"
install -m 0644 "$here/org.canonflow.EngineeringPlaybook.desktop" "$stage/usr/share/applications/"
install -m 0644 "$here/apparmor.profile" "$stage/etc/apparmor.d/$package"
install -m 0644 "$app/../../LICENSE" "$stage/usr/share/doc/$package/copyright"
cc -static -O2 -Wall -Wextra -Werror "$here/launcher.c" -o "$stage/usr/bin/engineering-playbook-desktop"
chmod 0755 "$stage/usr/bin/engineering-playbook-desktop"

cat > "$stage/DEBIAN/control" <<EOF
Package: $package
Version: 0.1.0
Architecture: $(dpkg --print-architecture)
Maintainer: CanonFlow Engineering
Section: devel
Priority: optional
Depends: apparmor, bubblewrap, python3 (>= 3.12), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, gir1.2-webkit-6.0
Description: Native desktop companion for the CanonFlow Engineering Playbook
EOF

cat > "$stage/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ] && [ -r /sys/module/apparmor/parameters/enabled ] &&
    grep -Fxq Y /sys/module/apparmor/parameters/enabled; then
    /usr/sbin/apparmor_parser -r /etc/apparmor.d/canonflow-engineering-playbook-desktop
fi
EOF
cat > "$stage/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -r /sys/kernel/security/apparmor/profiles ] &&
    grep -q '^canonflow-engineering-playbook-desktop ' /sys/kernel/security/apparmor/profiles; then
    /usr/sbin/apparmor_parser -R /etc/apparmor.d/canonflow-engineering-playbook-desktop
fi
EOF
chmod 0755 "$stage/DEBIAN/postinst" "$stage/DEBIAN/prerm"
dpkg-deb --root-owner-group --build "$stage" "$target"
