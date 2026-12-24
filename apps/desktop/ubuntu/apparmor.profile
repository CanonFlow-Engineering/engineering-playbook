abi <abi/4.0>,
include <tunables/global>

profile canonflow-engineering-playbook-desktop /usr/bin/engineering-playbook-desktop flags=(unconfined) {
  userns,
  /usr/bin/python3{,.12} ix,
  /usr/bin/bwrap ix,
  /usr/bin/xdg-dbus-proxy ix,
  /usr/lib/@{multiarch}/webkitgtk-6.0/* ix,
}
