/* 裸機韌體用的版本：只有主迴圈會送事件，沒有人會打斷它，所以什麼都不必做。 */
#include "event.h"

void event_lock(void)
{
}

void event_unlock(void)
{
}
