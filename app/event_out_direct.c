/* 裸機韌體用的輸出端：只有主迴圈會送事件，沒有人會打斷它，所以不必上鎖，當場送完。 */
#include "board.h"
#include "event.h"

void event_lock(void)
{
}

void event_unlock(void)
{
}

void event_write(const char *line, size_t len)
{
    board_uart_write(line, len);
}

void event_halt(void)
{
}
