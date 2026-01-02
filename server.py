from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi import FastAPI, Request
from pydantic import BaseModel
import time
import datetime as dt
import json
import uvicorn
import pymysql
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
import joblib
import numpy as np
from datetime import datetime, timedelta
import os

# 数据库连接
db = pymysql.connect(host='localhost', user='root', password='123456', database='busbookingsystem')
cursor = db.cursor()

Now_Username = "Now_Username"
Now_Password = "Now_Password"
Now_Email = "Now_Email"
Now_Type = "Now_Type"
Now_ID = ""

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")

# 设置CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", include_in_schema=False)
async def redirect_to_login():
    return RedirectResponse(url="/static/login.html")


# 创建数据模型
class Login(BaseModel):
    username: str
    password: str


@app.post("/login")
async def login(login: Login):
    global Now_Username, Now_Password, Now_Email, Now_Type, Now_ID
    username = login.username
    password = login.password
    print(f"登录尝试: username={username}, password={password}")

    cursor.execute("SELECT * FROM users")
    results = cursor.fetchall()
    can_login = 0
    first_not = False

    for row in results:
        if username == row[0] and password == row[4]:
            Now_Username = row[2]
            Now_Password = row[4]
            Now_Email = row[3]
            Now_Type = row[1]
            Now_ID = row[0]
            first_not = row[5]
            can_login = 1
            break

    if can_login == 1:
        sql = f"UPDATE users SET is_first_login = FALSE WHERE userId = '{Now_ID}'"
        cursor.execute(sql)
        db.commit()
        return {'status': 'success', 'userType': Now_Type, 'init': first_not}

    if username == 'admin':
        return {'status': 'success'}

    return {'status': 'fail'}


class Query(BaseModel):
    date: str
    userType: str


def makeUpdate():
    # 将已发车的"已预约"订单自动改为"已完成"
    try:
        sql_update_1 = f"""
            SELECT buses.busId, buses.date, buses.time, bookings.bookingId 
            FROM bookings 
            JOIN buses ON bookings.busId = buses.busId 
            WHERE bookings.status = '已预约' AND bookings.userId = '{Now_ID}'
        """
        cursor.execute(sql_update_1)
        results = cursor.fetchall()
        now = dt.datetime.now()

        for row in results:
            bus_datetime = dt.datetime.combine(row[1], row[2])
            if now > bus_datetime:
                sql_update_2 = f"UPDATE bookings SET status = '已完成' WHERE bookingId = {row[3]}"
                cursor.execute(sql_update_2)
                db.commit()
    except Exception as e:
        print(f"makeUpdate 出错: {e}")


@app.post("/queryAll")
async def queryAll(query: Query):
    d = query.date
    userType = query.userType

    if userType == "admin":
        sql = "SELECT * FROM buses ORDER BY date DESC, time DESC"
    else:
        sql = f"SELECT * FROM buses WHERE busId NOT IN " \
              f"(SELECT busId FROM bookings WHERE userId = '{Now_ID}' " \
              f"AND (status = '已预约' OR status = '已完成'))"

    cursor.execute(sql)
    results = cursor.fetchall()

    all_info = []
    for row in results:
        if d != "any":
            date_string = row[4].strftime("%Y-%m-%d")
            if date_string != d:
                continue

        total_seconds = int(row[5].total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        time_str = f"{hours:02d}:{minutes:02d}"

        bus_info = {
            "busId": row[0],
            "origin": row[1],
            "destination": row[2],
            "busType": row[3],
            "time": time_str,
            "date": row[4].strftime("%Y-%m-%d"),
            "plate": row[6],
            "totalSeats": row[7],
            "seats": row[8],
        }

        if userType == "学生" and bus_info["busType"] != "师生车":
            continue

        all_info.append(bus_info)

    return all_info


class User(BaseModel):
    userId: str


@app.post("/queryBooked")
async def queryBooked(user: User):
    id = user.userId
    print(id)
    makeUpdate()

    sql = ("SELECT buses.busId,buses.origin,buses.destination,buses.date,buses.time,"
           "buses.busType,buses.plate,bookings.userId "
           "FROM buses JOIN bookings ON buses.busId = bookings.busId "
           "WHERE bookings.status = %s AND bookings.userId = %s")
    cursor.execute(sql, ('已预约', Now_ID))

    all_booked = []
    results = cursor.fetchall()
    for row in results:
        date_str = row[3].strftime("%Y-%m-%d")
        total_seconds = int(row[4].total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        time_str = f"{hours:02d}:{minutes:02d}"

        new_one = {
            "busId": row[0],
            "origin": row[1],
            "destination": row[2],
            "date": date_str,
            "time": time_str,
            "busType": row[5],
            "plate": row[6]
        }
        all_booked.append(new_one)

    return all_booked


@app.post("/queryFinished")
async def queryFinished(user: User):
    id = user.userId or Now_ID or "0"
    makeUpdate()

    cursor.execute(
        "SELECT buses.busId,buses.origin,buses.destination,buses.date,buses.time,"
        "buses.busType,buses.plate,bookings.userId,bookings.status "
        "FROM buses JOIN bookings ON buses.busId = bookings.busId "
        f"WHERE (status = '已取消' OR status = '已完成') AND userId = '{id}' "
        "ORDER BY buses.date DESC,buses.time DESC"
    )

    all_finished = []
    results = cursor.fetchall()
    if not results:
        return []

    for row in results:
        hours, remainder = divmod(row[4].total_seconds(), 3600)
        minutes, seconds = divmod(remainder, 60)
        time_str = f"{int(hours):02}:{int(minutes):02}:{int(seconds):02}"

        if row[8] == "已取消":
            new_one = {
                "status": "unbooked",
                "busId": row[0],
                "origin": row[1],
                "destination": row[2],
                "time": time_str,
                "busType": row[5],
                "plate": row[6],
                "date": row[3]
            }
        elif row[8] == "已完成":
            new_one = {
                "status": "finished",
                "busId": row[0],
                "origin": row[1],
                "destination": row[2],
                "time": time_str,
                "busType": row[5],
                "plate": row[6],
                "date": row[3]
            }
        all_finished.append(new_one)

    return all_finished


@app.post("/queryUser")
async def queryUser(user: User):
    query_user_id = user.userId

    try:
        cursor.execute(
            "SELECT userId, userType, username, email FROM users WHERE userId = %s",
            (query_user_id,)
        )
        user_data = cursor.fetchone()

        if not user_data:
            return {"status": "notfound", "message": "用户不存在"}

        return {
            "status": "success",
            "userType": user_data[1],
            "username": user_data[2],
            "email": user_data[3]
        }
    except Exception as e:
        print(f"查询用户信息失败: {e}")
        return {"status": "error", "message": str(e)}


class UserInfo(BaseModel):
    userId: str
    userType: str
    username: str
    email: str


@app.post("/submitUser")
async def submitUser(user: UserInfo):
    userId = user.userId
    username = user.username
    email = user.email

    try:
        sql = "UPDATE users SET username = %s, email = %s WHERE userId = %s"
        cursor.execute(sql, (username, email, userId))
        db.commit()

        if cursor.rowcount > 0:
            global Now_Username, Now_Email
            Now_Username = username
            Now_Email = email
            return {"status": "success"}
        else:
            return {"status": "notfound"}
    except Exception as e:
        print("更新用户信息失败:", e)
        return {"status": "error"}


class Password(BaseModel):
    originPassword: str
    newPassword: str


@app.post("/changePassword")
async def change_password(p: Password):
    originPassword = p.originPassword
    newPassword = p.newPassword
    userId = Now_ID

    if originPassword != Now_Password:
        return {"status": "passwordWrong"}

    sql = f"UPDATE users SET password = '{newPassword}' WHERE userId = '{userId}' AND password = '{originPassword}'"
    cursor.execute(sql)
    db.commit()
    return {"status": "success"}


class Book(BaseModel):
    userId: str
    busId: str


@app.post("/book")
async def book(book: Book):
    userid = book.userId
    busid = book.busId

    sql = f"SELECT * from buses WHERE busId = {busid}"
    cursor.execute(sql)
    results = cursor.fetchall()
    reseat = results[0][8]

    if reseat <= 0:
        return {"status": "full"}
    else:
        return {"status": "available"}


@app.post("/payed")
async def payed(book: Book):
    userid = Now_ID
    busid = book.busId
    now_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())

    sql_1 = f"UPDATE buses SET available_seats = available_seats-1 WHERE busId = {busid}"
    cursor.execute(sql_1)

    sql_2 = f"INSERT INTO bookings (userId, busId, status, created_at) VALUES('{userid}', {busid}, '已预约', '{now_time}')"
    cursor.execute(sql_2)
    db.commit()

    return {"status": "success"}


@app.post("/unbook")
async def unbook(book: Book):
    userid = Now_ID
    busid = book.busId

    sql_1 = f"UPDATE buses SET available_seats = available_seats + 1 WHERE busId = {busid}"
    cursor.execute(sql_1)

    sql_2 = f"UPDATE bookings SET status = '已取消' where busId = {busid} AND userId = '{userid}' AND status = '已预约'"
    cursor.execute(sql_2)
    db.commit()

    return {"status": "success"}


@app.post("/initPassword")
async def init_password(user: User):
    userId = user.userId

    try:
        cursor.execute("SELECT * FROM users WHERE userId = %s", (userId,))
        user_exists = cursor.fetchone()

        if not user_exists:
            return {"status": "notfound", "message": "用户不存在"}

        initial_password = "123456"
        sql = "UPDATE users SET password = %s WHERE userId = %s"
        cursor.execute(sql, (initial_password, userId))
        db.commit()

        if cursor.rowcount > 0:
            print(f"管理员重置了用户 {userId} 的密码")
            return {"status": "success"}
        else:
            return {"status": "error", "message": "重置失败"}
    except Exception as e:
        print(f"重置密码出错: {e}")
        return {"status": "error", "message": str(e)}


class Bus(BaseModel):
    origin: str
    destination: str
    busType: str
    date: str
    time: str
    plate: str
    seats: str


@app.post("/addBus")
async def addBus(bus: Bus):
    new_origin = bus.origin
    new_destination = bus.destination
    new_busType = bus.busType
    new_date = bus.date
    new_time = bus.time
    new_plate = bus.plate
    new_seats = bus.seats

    sql = f"INSERT INTO buses (origin, destination, busType, date, time, plate, total_seats, available_seats) " \
          f"VALUES ('{new_origin}','{new_destination}','{new_busType}','{new_date}'," \
          f"'{new_time}','{new_plate}','{new_seats}','{new_seats}')"

    cursor.execute(sql)
    db.commit()
    return {'status': 'success'}


class BusId(BaseModel):
    busId: str


@app.post("/deleteBus")
async def deleteBus(busId: BusId):
    try:
        id_to_delete = busId.busId

        check_sql = "SELECT COUNT(*) FROM bookings WHERE busId = %s AND status = '已预约'"
        cursor.execute(check_sql, (id_to_delete,))
        booked_count = cursor.fetchone()[0]

        if booked_count > 0:
            return {'status': 'booked'}

        delete_sql = "DELETE FROM buses WHERE busId = %s"
        cursor.execute(delete_sql, (id_to_delete,))
        db.commit()

        if cursor.rowcount > 0:
            return {'status': 'success'}
        else:
            return {'status': 'notfound'}
    except Exception as e:
        print("删除班车出错:", e)
        return {'status': 'error'}


# ==== 需求预测相关模型（只使用随机森林）====
class DemandPredictor:
    def __init__(self):
        self.model = None
        self.features = ['weekday', 'hour', 'month', 'origin_id',
                         'destination_id', 'bus_type_id', 'is_peak']
        self.model_file = 'demand_model.pkl'
        self.init_historical_data()
        self.historical_time_slots = self.extract_historical_time_slots()
        # 确保模型已加载或训练
        self.ensure_model()

    def ensure_model(self):
        """确保模型已加载，如果没有则训练"""
        if not self.load_model():
            print("🚨 随机森林模型未找到，开始训练...")
            if self.train_model():
                print("✅ 随机森林模型训练完成")
            else:
                print("❌ 模型训练失败")

    def load_model(self):
        """加载已保存的模型"""
        try:
            if os.path.exists(self.model_file):
                self.model = joblib.load(self.model_file)
                print(f"✅ 加载随机森林模型: {self.model_file}")
                return True
            return False
        except Exception as e:
            print(f"❌ 加载模型失败: {e}")
            return False

    def extract_historical_time_slots(self):
        try:
            sql = """
                  SELECT DISTINCT TIME_FORMAT(record_time, '%H:%i') as time_slot, bus_type
                  FROM historical_demand
                  ORDER BY bus_type, time_slot
                  """
            cursor.execute(sql)
            results = cursor.fetchall()

            time_slots = {}
            for time_str, bus_type in results:
                if bus_type not in time_slots:
                    time_slots[bus_type] = []
                time_slots[bus_type].append(time_str)

            return time_slots
        except Exception as e:
            print(f"提取历史时间段失败: {e}")
            return {
                '师生车': ['07:30', '08:00', '12:00', '13:30', '17:30', '18:00', '21:00'],
                '教职工车': ['08:00', '13:30', '18:00']
            }

    def get_seats_by_bus_type(self, bus_type):
        seat_config = {
            '师生车': 40,
            '教职工车': 30
        }
        return seat_config.get(bus_type, 40)

    def get_location_id(self, location):
        mapping = {'南湖': 0, '文昌': 1}
        return mapping.get(location, 0)

    def get_bus_type_id(self, bus_type):
        mapping = {'师生车': 0, '教职工车': 1}
        return mapping.get(bus_type, 0)

    def is_peak_hour(self, hour):
        return 1 if hour in [7, 8, 17, 18] else 0

    def init_historical_data(self):
        try:
            cursor.execute("SELECT COUNT(*) FROM historical_demand")
            count = cursor.fetchone()[0]
            if count == 0:
                self.collect_historical_data()
        except Exception as e:
            print(f"初始化历史数据时出错: {e}")

    def collect_historical_data(self):
        sql = """
              INSERT INTO historical_demand
              (record_date, record_time, origin, destination, bus_type,
               booked_count, total_seats, weekday, is_peak)
              SELECT b.date, \
                     b.time, \
                     b.origin, \
                     b.destination, \
                     b.busType,
                     (b.total_seats - b.available_seats) as booked_count,
                     b.total_seats,
                     DAYOFWEEK(b.date)                   as weekday,
                     CASE WHEN HOUR (b.time) IN (7,8,17,18) THEN 1 ELSE 0 END as is_peak
              FROM buses b
              WHERE b.date < CURDATE()
              ON DUPLICATE KEY \
              UPDATE booked_count = \
              VALUES (booked_count)
              """
        cursor.execute(sql)
        db.commit()

    def prepare_training_data(self):
        sql = """
              SELECT weekday, HOUR (record_time) as hour, MONTH (record_date) as month, origin, destination, bus_type, is_peak, booked_count
              FROM historical_demand
              WHERE record_date >= DATE_SUB(CURDATE(), INTERVAL 3 MONTH)
              """
        cursor.execute(sql)
        data = cursor.fetchall()

        if len(data) < 50:
            print(f"⚠️ 历史数据不足，只有 {len(data)} 条记录，需要至少50条")
            return None

        df = pd.DataFrame(data, columns=['weekday', 'hour', 'month', 'origin',
                                         'destination', 'bus_type', 'is_peak', 'booked_count'])

        df['origin_id'] = df['origin'].map(self.get_location_id)
        df['destination_id'] = df['destination'].map(self.get_location_id)
        df['bus_type_id'] = df['bus_type'].map(self.get_bus_type_id)

        return df

    def train_model(self):
        """训练随机森林模型"""
        print("🔄 开始收集历史数据...")
        self.collect_historical_data()

        print("🔄 准备训练数据...")
        df = self.prepare_training_data()

        if df is None or len(df) < 50:
            print("❌ 数据不足，无法训练随机森林模型")
            return False

        X = df[self.features]
        y = df['booked_count']

        print(f"🔄 训练随机森林模型，样本数: {len(df)}")
        print(f"   特征: {self.features}")
        print(f"   特征维度: {X.shape}")
        print(f"   目标变量范围: {y.min()} - {y.max()}")

        # 使用随机森林回归
        self.model = RandomForestRegressor(
            n_estimators=100,  # 增加树的数量提高准确性
            max_depth=10,  # 控制树深度防止过拟合
            min_samples_split=5,  # 最小分裂样本数
            min_samples_leaf=2,  # 叶节点最小样本数
            random_state=42,
            n_jobs=-1  # 使用所有CPU核心
        )

        self.model.fit(X, y)

        # 保存模型
        joblib.dump(self.model, self.model_file)

        # 评估模型
        train_score = self.model.score(X, y)
        print(f"✅ 随机森林模型训练完成!")
        print(f"   训练集R²分数: {train_score:.4f}")
        print(f"   特征重要性:")
        for feature, importance in zip(self.features, self.model.feature_importances_):
            print(f"     {feature}: {importance:.4f}")

        return True

    def predict_single(self, date_str, time_str, origin, destination, bus_type):
        """使用随机森林进行预测"""
        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            hour = int(time_str.split(':')[0])

            features = np.array([[
                date_obj.weekday() + 1,  # 星期几
                hour,  # 小时
                date_obj.month,  # 月份
                self.get_location_id(origin),  # 出发地
                self.get_location_id(destination),  # 目的地
                self.get_bus_type_id(bus_type),  # 班车类型
                self.is_peak_hour(hour)  # 是否高峰
            ]])

            if self.model is None:
                raise ValueError("随机森林模型未初始化，请先训练模型")

            # 使用随机森林进行预测
            prediction = self.model.predict(features)[0]

            # 确保预测值合理
            max_seats = self.get_seats_by_bus_type(bus_type)
            prediction = max(0, min(float(prediction), max_seats))

            return int(prediction)

        except Exception as e:
            print(f"随机森林预测失败: {e}")
            # 返回基于历史平均的预测
            return self.get_average_demand(bus_type, hour)

    def get_average_demand(self, bus_type, hour):
        """获取历史平均需求（备用）"""
        try:
            sql = """
                  SELECT AVG(booked_count) as avg_demand
                  FROM historical_demand
                  WHERE bus_type = %s AND HOUR (record_time) = %s
                  """
            cursor.execute(sql, (bus_type, hour))
            result = cursor.fetchone()

            if result and result[0] is not None:
                return int(result[0])
            else:
                # 默认值
                default_seats = self.get_seats_by_bus_type(bus_type)
                return int(default_seats * 0.6)
        except:
            default_seats = self.get_seats_by_bus_type(bus_type)
            return int(default_seats * 0.6)


# 创建预测器实例
predictor = DemandPredictor()


# 需求预测API端点
class PredictionRequest(BaseModel):
    start_date: str
    end_date: str
    origin: str = ""
    destination: str = ""
    bus_type: str = "师生车"


@app.post("/predictDemand")
async def predict_demand(request: PredictionRequest):
    """使用随机森林进行需求预测"""
    try:
        # 确保模型已加载
        if predictor.model is None:
            print("🚨 随机森林模型未初始化，正在训练...")
            if not predictor.train_model():
                return {"error": "模型训练失败，无法进行预测"}

        print(f"🔄 开始需求预测: {request.start_date} 到 {request.end_date}, 类型: {request.bus_type}")

        predictions = []
        current = datetime.strptime(request.start_date, '%Y-%m-%d')
        end = datetime.strptime(request.end_date, '%Y-%m-%d')

        # 处理"全部"的情况
        if not request.bus_type or request.bus_type == "全部":
            bus_types = ['师生车', '教职工车']
        else:
            bus_types = [request.bus_type]

        # 获取所有班车类型的时间段
        all_time_slots = []
        for bus_type in bus_types:
            time_slots = predictor.historical_time_slots.get(bus_type, ['08:00', '12:00', '18:00'])
            all_time_slots.extend(time_slots)

        # 去重
        time_slots = list(set(all_time_slots))
        time_slots.sort()

        print(f"   预测班车类型: {bus_types}")
        print(f"   使用时间段: {time_slots}")

        # 确定路线
        origins = ['南湖', '文昌'] if not request.origin else [request.origin]
        destinations = ['南湖', '文昌'] if not request.destination else [request.destination]

        # 统计工作日和周末
        weekday_count = 0
        weekend_count = 0

        while current <= end:
            date_str = current.strftime('%Y-%m-%d')
            weekday = current.weekday()  # 0=周一, 6=周日

            # 记录日期类型
            if weekday < 5:
                weekday_count += 1
            else:
                weekend_count += 1

            # 预测所有日期（包括周末）
            for bus_type in bus_types:  # 循环所有班车类型
                # 获取该班车类型的时间段
                type_time_slots = predictor.historical_time_slots.get(bus_type, time_slots)

                for time_str in type_time_slots:
                    for origin in origins:
                        for destination in destinations:
                            if origin == destination:
                                continue

                            # 获取固定座位数
                            fixed_seats = predictor.get_seats_by_bus_type(bus_type)

                            # 使用随机森林预测需求
                            predicted = predictor.predict_single(
                                date_str, time_str, origin, destination, bus_type
                            )

                            # 计算占用率
                            occupancy_rate = predicted / fixed_seats * 100

                            # 根据日期类型调整建议
                            day_type = "工作日" if weekday < 5 else "周末"

                            # 生成建议（考虑周末需求可能不同）
                            if weekday < 5:  # 工作日
                                if predicted > fixed_seats * 0.8:  # 高需求 (>80%)
                                    suggested = fixed_seats
                                    suggestion = f"工作日高峰，建议满员发车"
                                elif predicted > fixed_seats * 0.5:  # 中等需求 (>50%)
                                    suggested = fixed_seats
                                    suggestion = "工作日正常需求，建议正常发车"
                                else:  # 低需求
                                    suggested = min(25, fixed_seats) if bus_type == '师生车' else min(20, fixed_seats)
                                    suggestion = "工作日需求较低，可减少座位"
                            else:  # 周末
                                if predicted > fixed_seats * 0.7:  # 周末高需求 (>70%)
                                    suggested = fixed_seats
                                    suggestion = f"周末需求较高，建议满员发车"
                                elif predicted > fixed_seats * 0.3:  # 周末中等需求 (>30%)
                                    suggested = fixed_seats
                                    suggestion = "周末正常需求，建议正常发车"
                                else:  # 周末低需求
                                    suggested = min(20, fixed_seats) if bus_type == '师生车' else min(15, fixed_seats)
                                    suggestion = "周末需求较低，可减少座位或合并班次"

                            predictions.append({
                                'date': date_str,
                                'time': time_str,
                                'origin': origin,
                                'destination': destination,
                                'predicted': predicted,
                                'suggested': suggested,
                                'fixed_seats': fixed_seats,
                                'confidence': 0.8,
                                'bus_type': bus_type,
                                'occupancy_rate': f'{occupancy_rate:.1f}%',
                                'suggestion': suggestion,
                                'day_type': day_type,
                                'weekday': weekday  # 0=周一, 6=周日
                            })

            current += timedelta(days=1)

        print(f"✅ 预测完成，生成 {len(predictions)} 条预测结果")
        return predictions

    except Exception as e:
        print(f"❌ 预测出错: {e}")
        import traceback
        traceback.print_exc()
        return {"error": f"预测失败: {str(e)}"}

@app.post("/trainModel")
async def train_model():
    """手动训练随机森林模型"""
    print("🔄 收到手动训练模型请求")
    success = predictor.train_model()
    if success:
        return {'status': 'success', 'message': '随机森林模型训练完成'}
    else:
        return {'status': 'insufficient_data', 'message': '数据不足，无法训练模型'}


@app.post("/getHistoricalDemand")
async def get_historical_demand():
    """获取历史需求数据"""
    sql = """
          SELECT DATE_FORMAT(record_date, '%Y-%m-%d') as date,
                 DATE_FORMAT(record_time, '%H:%i') as time,
                 origin,
                 destination,
                 bus_type,
                 booked_count,
                 total_seats,
                 CONCAT(ROUND(booked_count/total_seats*100, 1), '%') as occupancy_rate
          FROM historical_demand
          ORDER BY record_date DESC, record_time DESC
              LIMIT 100
          """
    cursor.execute(sql)
    results = cursor.fetchall()

    data = []
    for row in results:
        data.append({
            'date': row[0],
            'time': row[1],
            'origin': row[2],
            'destination': row[3],
            'bus_type': row[4],
            'booked_count': row[5],
            'total_seats': row[6],
            'occupancy_rate': row[7]
        })

    return data


class ScheduleSuggestion(BaseModel):
    date: str
    time: str
    origin: str
    destination: str
    bus_type: str
    suggested_seats: int


@app.post("/addSuggestedSchedule")
async def add_suggested_schedule(suggestion: ScheduleSuggestion):
    """添加建议的班次"""
    try:
        sql = """
              INSERT INTO buses
              (origin, destination, busType, date, time, plate, total_seats, available_seats)
              VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
              """

        import random
        plate = f"苏C{random.randint(10000, 99999)}"

        cursor.execute(sql, (
            suggestion.origin, suggestion.destination, suggestion.bus_type,
            suggestion.date, suggestion.time + ":00", plate,
            suggestion.suggested_seats, suggestion.suggested_seats
        ))
        db.commit()

        return {'status': 'success', 'plate': plate}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}


# 服务器启动时自动训练模型
@app.on_event("startup")
async def startup_event():
    """服务器启动时自动检查并训练模型"""
    print("🚀 服务器启动...")
    print("🔍 检查随机森林模型...")

    # 确保历史数据已收集
    predictor.init_historical_data()

    # 检查模型是否存在
    if not os.path.exists(predictor.model_file):
        print("📊 模型文件不存在，开始训练...")
        success = predictor.train_model()
        if success:
            print("✅ 随机森林模型训练完成")
        else:
            print("⚠️ 模型训练失败，可能需要更多历史数据")
    else:
        predictor.load_model()


# 运行应用
if __name__ == "__main__":
    uvicorn.run(app, host="localhost", port=8000)