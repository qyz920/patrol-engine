# 巡检清单（所有点位 + 当前进度）
PatrolPoint[] points
int32 current_index   # 当前正在巡检的点位下标，-1 表示未开始/已完成
float64 elapsed_sec   # 当前巡检已耗时
float64 remaining_sec # 当前巡检剩余时间
