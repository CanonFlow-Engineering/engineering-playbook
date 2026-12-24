/* Launch only the installed app, with Python's user imports disabled. */
#define _GNU_SOURCE

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(void)
{
    const char *const allowed[] = {
        "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE",
        "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS", "AT_SPI_BUS_ADDRESS",
        "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP", "XDG_DATA_HOME",
        "XDG_CONFIG_HOME", "XDG_CACHE_HOME"
    };
    char *environment[sizeof(allowed) / sizeof(allowed[0]) + 2] = {
        "PATH=/usr/bin:/bin"
    };
    size_t count = 1;
    for (size_t index = 0; index < sizeof(allowed) / sizeof(allowed[0]); ++index) {
        const char *value = getenv(allowed[index]);
        if (value && asprintf(&environment[count++], "%s=%s", allowed[index], value) < 0) {
            fputs("Engineering Playbook: unable to prepare the desktop environment.\n", stderr);
            return 1;
        }
    }
    environment[count] = NULL;

    char *arguments[] = {
        "/usr/bin/python3", "-I", "-B", "-c",
        "import runpy, sys; "
        "sys.path.insert(0, '/usr/lib/canonflow-engineering-playbook-desktop'); "
        "runpy.run_path('/usr/lib/canonflow-engineering-playbook-desktop/app.py', run_name='__main__')",
        NULL
    };
    execve(arguments[0], arguments, environment);
    perror("Engineering Playbook");
    return 1;
}
