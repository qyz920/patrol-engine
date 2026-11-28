# 当前时间信息
builtin_interfaces/Time stamp
int8 hour
int8 minute
bool is_daytime   # 6:00-18:00 为 True
string time_source # "local" / "ntp"
float64 offset_sec # 如果经过联网校准，此值记录与本地时钟的偏差
