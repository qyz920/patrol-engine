# 巡检点位
string id           # 点位唯一标识，如 "POINT_01"
string name         # 点位名称，如 "入口"
float64 x           # 坐标 x
float64 y           # 坐标 y
string action_type  # 动作类型：inspect / take_photo / park
bool visited        # 是否已完成巡检
