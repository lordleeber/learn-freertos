#include "debounce.h"

bool debounce_sample(struct debounce *d, bool level_pressed)
{
    if (level_pressed == d->pressed) {
        d->differ = 0; /* 又變回來了，剛才只是彈跳 */
        return false;
    }
    if (++d->differ < DEBOUNCE_SAMPLES) {
        return false;
    }
    d->pressed = level_pressed;
    d->differ = 0;
    return true;
}

bool debounce_idle(const struct debounce *d)
{
    return !d->pressed && d->differ == 0;
}
