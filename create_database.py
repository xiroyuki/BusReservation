import pymysql
import datetime
import random

# MySQL数据存储目录: D:\ProgramData\MySQL\MySQL Server 8.0\Data\
def create_database_and_tables():
    # 创建数据库和表结构
    try:
        # 连接到MySQL
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='123456',
            port=3306,
            charset='utf8mb4'
        )

        cursor = connection.cursor()

        print("1. 创建数据库...")
        cursor.execute(
            "CREATE DATABASE IF NOT EXISTS busbookingsystem DEFAULT CHARACTER SET utf8mb4 DEFAULT COLLATE utf8mb4_unicode_ci;")
        cursor.execute("USE busbookingsystem;")

        print("2. 创建users表...")
        cursor.execute("""
                       CREATE TABLE IF NOT EXISTS users
                       (
                           userId
                           VARCHAR
                       (
                           50
                       ) PRIMARY KEY,
                           userType ENUM
                       (
                           '学生',
                           '教师',
                           '管理员'
                       ) NOT NULL,
                           username VARCHAR
                       (
                           100
                       ) NOT NULL,
                           email VARCHAR
                       (
                           100
                       ),
                           password VARCHAR
                       (
                           100
                       ) NOT NULL,
                           is_first_login BOOLEAN DEFAULT TRUE
                           );
                       """)

        print("3. 创建buses表...")
        cursor.execute("""
                       CREATE TABLE IF NOT EXISTS buses
                       (
                           busId
                           INT
                           PRIMARY
                           KEY
                           AUTO_INCREMENT,
                           origin
                           VARCHAR
                       (
                           100
                       ) NOT NULL,
                           destination VARCHAR
                       (
                           100
                       ) NOT NULL,
                           busType ENUM
                       (
                           '师生车',
                           '教职工车'
                       ) NOT NULL,
                           date DATE NOT NULL,
                           time TIME NOT NULL,
                           plate VARCHAR
                       (
                           20
                       ) NOT NULL,
                           total_seats INT NOT NULL,
                           available_seats INT NOT NULL
                           );
                       """)

        print("4. 创建bookings表...")
        cursor.execute("""
                       CREATE TABLE IF NOT EXISTS bookings
                       (
                           bookingId
                           INT
                           PRIMARY
                           KEY
                           AUTO_INCREMENT,
                           userId
                           VARCHAR
                       (
                           50
                       ) NOT NULL,
                           busId INT NOT NULL,
                           status ENUM
                       (
                           '已预约',
                           '已完成',
                           '已取消'
                       ) DEFAULT '已预约',
                           created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                           FOREIGN KEY
                       (
                           userId
                       ) REFERENCES users
                       (
                           userId
                       ),
                           FOREIGN KEY
                       (
                           busId
                       ) REFERENCES buses
                       (
                           busId
                       )
                           );
                       """)

        print("5. 创建需求预测相关表...")
        cursor.execute("""
                       CREATE TABLE IF NOT EXISTS demand_predictions
                       (
                           prediction_id
                           INT
                           AUTO_INCREMENT
                           PRIMARY
                           KEY,
                           predict_date
                           DATE
                           NOT
                           NULL,
                           predict_time
                           TIME
                           NOT
                           NULL,
                           origin
                           VARCHAR
                       (
                           50
                       ),
                           destination VARCHAR
                       (
                           50
                       ),
                           predicted_count INT,
                           actual_count INT DEFAULT NULL,
                           confidence FLOAT DEFAULT 0.7,
                           created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                           INDEX idx_date
                       (
                           predict_date
                       ),
                           INDEX idx_route
                       (
                           origin,
                           destination
                       )
                           );
                       """)

        cursor.execute("""
                       CREATE TABLE IF NOT EXISTS historical_demand
                       (
                           record_id
                           INT
                           AUTO_INCREMENT
                           PRIMARY
                           KEY,
                           record_date
                           DATE
                           NOT
                           NULL,
                           record_time
                           TIME
                           NOT
                           NULL,
                           origin
                           VARCHAR
                       (
                           50
                       ),
                           destination VARCHAR
                       (
                           50
                       ),
                           bus_type VARCHAR
                       (
                           20
                       ),
                           booked_count INT,
                           total_seats INT,
                           weekday INT,
                           is_peak BOOLEAN,
                           created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                           );
                       """)

        print("6. 插入测试数据...")
        # 清空旧数据（如果有）
        cursor.execute("DELETE FROM bookings;")
        cursor.execute("DELETE FROM users;")
        cursor.execute("DELETE FROM buses;")
        cursor.execute("ALTER TABLE buses AUTO_INCREMENT = 1;")
        cursor.execute("ALTER TABLE bookings AUTO_INCREMENT = 1;")

        # 插入用户数据
        users_data = [
            ('1', '学生', '11', '11@cumt.edu.cn', '1', True),
            ('2', '教师', '22', '22@cumt.edu.cn', '2', True),
            ('1001', '学生', '张三', 'zhangsan@example.com', '123456', True),
            ('1002', '教师', '李老师', 'lilaoshi@example.com', '123456', False),
            ('admin', '管理员', '系统管理员', 'admin@cumt.edu.cn', '123456', False)
        ]

        cursor.executemany("""
                           INSERT INTO users (userId, userType, username, email, password, is_first_login)
                           VALUES (%s, %s, %s, %s, %s, %s)
                           """, users_data)

        print("7. 生成班车数据...")
        buses_data = []
        today = datetime.date.today()

        history_start_date = datetime.date(2025, 3, 1)
        history_end_date = today - datetime.timedelta(days=1)  # 昨天为止是历史

        print(f"历史数据时间范围: {history_start_date} 到 {history_end_date}")
        print(f"未来数据时间范围: {today} 到 {today + datetime.timedelta(days=6)}")
        print(f"生成 {history_start_date} 到 {history_end_date} 的历史数据...")

        # 计算历史数据的天数
        history_days = (history_end_date - history_start_date).days + 1

        for day_offset in range(history_days):
            current_date = history_start_date + datetime.timedelta(days=day_offset)
            weekday = current_date.weekday()  # 0=周一, 6=周日

            # 根据星期几生成不同的班次模式
            if weekday < 5:  # 周一到周五
                # 工作日模式 - 更多班次
                time_slots = [
                    ('07:10', 0.4, 0.2),  # 时间, 师生车比例, 教职工车比例
                    ('07:20', 0.9, 0.8),
                    ('07:30', 0.4, 0.3),
                    ('07:40', 0.4, 0.1),
                    ('11:50', 0.8, 0.2),
                    ('12:00', 0.8, 0.2),
                    ('12:10', 0.7, 0.6),
                    ('13:20', 0.7, 0.6),
                    ('13:30', 0.5, 0.5),
                    ('17:50', 0.9, 0.5),
                    ('18:00', 0.8, 0.6),
                    ('18:10', 0.8, 0.2),
                    ('20:50', 0.8, 0.5),
                    ('21:00', 0.9, 0.9)
                ]
            else:  # 周末
                # 周末模式 - 较少班次
                time_slots = [
                    ('08:30', 0.4, 0.1),
                    ('13:00', 0.5, 0.1),
                    ('18:30', 0.6, 0.2),
                    ('21:00', 0.3, 0.2)
                ]

            for time_str, student_ratio, teacher_ratio in time_slots:
                # 南湖→文昌（师生车）
                total_seats = 40
                booked = int(total_seats * student_ratio * (0.8 + random.random() * 0.4))
                booked = min(max(booked, 0), total_seats)
                available = total_seats - booked

                buses_data.append((
                    '南湖', '文昌', '师生车', current_date,
                    time_str + ':00',
                    f'苏C{random.randint(10000, 19999)}',
                    total_seats, available
                ))

                # 文昌→南湖（师生车）
                booked2 = int(total_seats * student_ratio * (0.7 + random.random() * 0.4))
                booked2 = min(max(booked2, 0), total_seats)
                available2 = total_seats - booked2

                buses_data.append((
                    '文昌', '南湖', '师生车', current_date,
                    time_str + ':00',
                    f'苏C{random.randint(20000, 29999)}',
                    total_seats, available2
                ))

                # 教职工车（数量较少）
                if random.random() > 0.3:  # 70%的概率有教职工车
                    teacher_seats = 30
                    teacher_booked = int(teacher_seats * teacher_ratio * (0.6 + random.random() * 0.4))
                    teacher_booked = min(max(teacher_booked, 0), teacher_seats)
                    teacher_available = teacher_seats - teacher_booked

                    # 随机选择方向
                    direction = random.choice(['南湖→文昌', '文昌→南湖'])
                    origin, destination = direction.split('→')

                    buses_data.append((
                        origin, destination, '教职工车', current_date,
                        time_str + ':00',
                        f'苏C{random.randint(30000, 39999)}',
                        teacher_seats, teacher_available
                    ))

        # 生成未来7天的数据（从今天开始）
        print(f"生成 {today} 开始的未来7天数据...")

        future_buses_data = [
            # 第1天
            [
                ('南湖', '文昌', '师生车', today, '12:00:00', '苏C11111', 40, 40),
                ('文昌', '南湖', '师生车', today, '12:00:00', '苏C22222', 40, 40),
                ('南湖', '文昌', '师生车', today, '18:00:00', '苏C33333', 40, 30),
                ('文昌', '南湖', '师生车', today, '21:00:00', '苏C44444', 40, 0),
                ('南湖', '文昌', '教职工车', today, '13:30:00', '苏C88888', 30, 13),
                ('文昌', '南湖', '教职工车', today, '13:30:00', '苏C99999', 30, 13),
            ],
            # 第2天
            [
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=1), '07:30:00', '苏C55555', 40, 40),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=1), '18:00:00', '苏C66666', 40, 25),
                ('南湖', '文昌', '教职工车', today + datetime.timedelta(days=1), '18:00:00', '苏C77777', 30, 10),
            ],
            # 第3天
            [
                ('文昌', '南湖', '教职工车', today + datetime.timedelta(days=2), '07:20:00', '苏C88888', 30, 10),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=2), '12:00:00', '苏C88889', 40, 15),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=2), '18:00:00', '苏C88890', 40, 20),
            ],
            # 第4天
            [
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=3), '07:30:00', '苏C10101', 40, 8),
                ('文昌', '南湖', '教职工车', today + datetime.timedelta(days=3), '07:30:00', '苏C10102', 30, 12),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=3), '12:00:00', '苏C10103', 40, 20),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=3), '18:00:00', '苏C10104', 40, 10),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=3), '21:00:00', '苏C10105', 40, 25),
            ],
            # 第5天
            [
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=4), '07:30:00', '苏C10201', 40, 18),
                ('文昌', '南湖', '教职工车', today + datetime.timedelta(days=4), '07:30:00', '苏C10202', 30, 8),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=4), '12:00:00', '苏C10203', 40, 28),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=4), '18:00:00', '苏C10204', 40, 5),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=4), '21:00:00', '苏C10205', 40, 30),
            ],
            # 第6天
            [
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=5), '07:30:00', '苏C10301', 40, 25),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=5), '13:30:00', '苏C10302', 40, 22),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=5), '18:00:00', '苏C10303', 40, 18),
                ('文昌', '南湖', '教职工车', today + datetime.timedelta(days=5), '21:00:00', '苏C10304', 40, 15),
            ],
            # 第7天
            [
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=6), '07:30:00', '苏C10401', 40, 20),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=6), '12:00:00', '苏C10402', 40, 25),
                ('南湖', '文昌', '师生车', today + datetime.timedelta(days=6), '18:00:00', '苏C10403', 40, 12),
                ('文昌', '南湖', '师生车', today + datetime.timedelta(days=6), '21:00:00', '苏C10404', 40, 18),
                ('南湖', '文昌', '教职工车', today + datetime.timedelta(days=6), '21:00:00', '苏C10405', 30, 15),
            ]
        ]

        # 将未来7天数据添加到总列表
        for day_buses in future_buses_data:
            buses_data.extend(day_buses)

        # 插入所有班车数据
        print(f"插入 {len(buses_data)} 条班车数据...")

        # 批量插入数据
        batch_size = 1000
        for i in range(0, len(buses_data), batch_size):
            batch = buses_data[i:i + batch_size]
            cursor.executemany("""
                               INSERT INTO buses (origin, destination, busType, date, time, plate, total_seats,
                                                  available_seats)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                               """, batch)
            print(f"  已插入 {min(i + batch_size, len(buses_data))}/{len(buses_data)} 条记录")

        # 获取所有历史班车（2025年12月1日之前的）
        cursor.execute("SELECT busId, date, busType, total_seats, available_seats FROM buses WHERE date < %s",
                       (history_end_date,))
        historical_buses = cursor.fetchall()

        bookings_data = []
        for bus in historical_buses:
            bus_id, bus_date, bus_type, total_seats, available = bus
            booked_count = total_seats - available

            if booked_count > 0:
                # 为这个班次创建预订记录
                # 确定用户类型
                if bus_type == '师生车':
                    user_ids = ['1', '1001']  # 学生用户
                else:
                    user_ids = ['2', '1002']  # 教师用户

                # 创建多个预订记录
                for _ in range(min(booked_count, 5)):  # 最多5条预订记录
                    user_id = random.choice(user_ids)

                    # 创建预订时间（班次前1-3天）
                    booking_days_before = random.randint(1, 3)
                    booking_date = bus_date - datetime.timedelta(days=booking_days_before)
                    booking_time = datetime.datetime.combine(
                        booking_date,
                        datetime.time(random.randint(8, 20), random.randint(0, 59))
                    )

                    # 随机选择状态（已完成或已取消）
                    status = random.choices(['已完成', '已取消'], weights=[0.8, 0.2])[0]

                    bookings_data.append((
                        user_id, bus_id, status, booking_time
                    ))

        # 插入预订数据
        if bookings_data:
            print(f"插入 {len(bookings_data)} 条预订记录...")
            cursor.executemany("""
                               INSERT INTO bookings (userId, busId, status, created_at)
                               VALUES (%s, %s, %s, %s)
                               """, bookings_data)

        # 提交事务
        connection.commit()

        print("✅ 数据库创建成功！")

        # 统计数据
        cursor.execute("SELECT COUNT(*) FROM buses")
        total_buses = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM bookings")
        total_bookings = cursor.fetchone()[0]

        cursor.execute("SELECT MIN(date), MAX(date) FROM buses")
        date_range = cursor.fetchone()

        cursor.execute("""
                       SELECT COUNT(CASE WHEN available_seats = 0 THEN 1 END)                 as full_buses,
                              COUNT(CASE WHEN available_seats < total_seats * 0.3 THEN 1 END) as high_demand_buses,
                              AVG((total_seats - available_seats) / total_seats * 100)        as avg_occupancy_rate
                       FROM buses
                       """)
        stats = cursor.fetchone()

        print(f"\n📊 数据统计：")
        print(f"   班车总数：{total_buses} 条")
        print(f"   预订记录：{total_bookings} 条")
        print(f"   时间范围：{date_range[0]} 到 {date_range[1]}")
        print(f"   已满班次：{stats[0]} 个")
        print(f"   高需求班次：{stats[1]} 个")
        print(f"   平均占用率：{stats[2]:.1f}%")

        print(f"\n👤 测试账号：")
        print(f"   1. 学生账号: 1001 / 123456")
        print(f"   2. 教师账号: 1002 / 123456")
        print(f"   3. 管理员账号: admin / 123456")
        print(f"   4. 简单学生: 1 / 1")
        print(f"   5. 简单教师: 2 / 2")

        print(f"\n🚀 需求预测功能准备就绪！")
        print(f"   历史数据：{history_days} 天（{history_start_date} - {history_end_date}）")
        print(f"   未来数据：7 天（从 {today} 开始）")

        cursor.close()
        connection.close()

    except Exception as e:
        print(f"❌ 创建失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    create_database_and_tables()