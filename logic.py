import sqlite3
from config import DATABASE

# исправлено: создаём список кортежей для executemany — по одному элементу в каждом кортеже
skills = [(s,) for s in ['Python', 'SQL', 'API', 'Telegram']]
statuses = [(s,) for s in ['На этапе проектирования', 'В процессе разработки', 'Разработан. Готов к использованию.', 'Обновлен', 'Завершен. Не поддерживается']]

class DB_Manager:
    def __init__(self, database):
        self.database = database
        # создаём таблицы при инициализации, чтобы избежать ошибки "no such table"
        self.create_tables()
        
    def create_tables(self):
        conn = sqlite3.connect(self.database)
        # включим foreign keys на всякий случай (sqlite по умолчанию их не активирует)
        conn.execute('PRAGMA foreign_keys = ON;')
        with conn:
            # использую IF NOT EXISTS чтобы безопасно вызывать repeatedly
            conn.execute('''CREATE TABLE IF NOT EXISTS status (
                            status_id INTEGER PRIMARY KEY,
                            status_name TEXT
                        )''')
            conn.execute('''CREATE TABLE IF NOT EXISTS projects (
                            project_id INTEGER PRIMARY KEY,
                            user_id INTEGER,
                            project_name TEXT NOT NULL,
                            description TEXT,
                            url TEXT,
                            status_id INTEGER,
                            FOREIGN KEY(status_id) REFERENCES status(status_id)
                        )''') 
            conn.execute('''CREATE TABLE IF NOT EXISTS skills (
                            skill_id INTEGER PRIMARY KEY,
                            skill_name TEXT UNIQUE
                        )''')
            conn.execute('''CREATE TABLE IF NOT EXISTS project_skills (
                            project_id INTEGER,
                            skill_id INTEGER,
                            FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
                            FOREIGN KEY(skill_id) REFERENCES skills(skill_id)
                        )''')
            conn.commit()

    def __executemany(self, sql, data):
        conn = sqlite3.connect(self.database)
        conn.execute('PRAGMA foreign_keys = ON;')
        with conn:
            conn.executemany(sql, data)
            conn.commit()
    
    def __select_data(self, sql, data = tuple()):
        conn = sqlite3.connect(self.database)
        conn.execute('PRAGMA foreign_keys = ON;')
        with conn:
            cur = conn.cursor()
            cur.execute(sql, data)
            return cur.fetchall()
        
    def default_insert(self):
        sql = 'INSERT OR IGNORE INTO skills (skill_name) values(?)'
        data = skills
        self.__executemany(sql, data)
        sql = 'INSERT OR IGNORE INTO status (status_name) values(?)'
        data = statuses
        self.__executemany(sql, data)


    def insert_project(self, data):
        """
        data может быть:
         - одиночным кортежем (user_id, project_name, url, status_id)
         - или списком/итерацией кортежей для executemany
        """
        sql = """INSERT INTO projects 
(user_id, project_name, url, status_id) 
values(?, ?, ?, ?)"""
        # если передан одиночный кортеж, обернём в список
        if isinstance(data, (list, tuple)) and len(data) > 0 and isinstance(data[0], (list, tuple)):
            exec_data = data
        else:
            exec_data = [data]
        self.__executemany(sql, exec_data)


    def insert_skill(self, user_id, project_name, skill):
        sql = 'SELECT project_id FROM projects WHERE project_name = ? AND user_id = ?'
        res = self.__select_data(sql, (project_name, user_id))
        if not res:
            raise ValueError("Проект не найден для данного user_id и project_name")
        project_id = res[0][0]
        skill_row = self.__select_data('SELECT skill_id FROM skills WHERE skill_name = ?', (skill,))
        if not skill_row:
            # если скилл не найден — вставим его и получим id
            self.__executemany('INSERT OR IGNORE INTO skills (skill_name) VALUES (?)', [(skill,)])
            skill_row = self.__select_data('SELECT skill_id FROM skills WHERE skill_name = ?', (skill,))
        skill_id = skill_row[0][0]
        data = [(project_id, skill_id)]
        sql = 'INSERT OR IGNORE INTO project_skills VALUES(?, ?)'
        self.__executemany(sql, data)


    def get_statuses(self):
        sql="SELECT status_name FROM status"
        return [row[0] for row in self.__select_data(sql)]
        

    def get_status_id(self, status_name):
        sql = 'SELECT status_id FROM status WHERE status_name = ?'
        res = self.__select_data(sql, (status_name,))
        if res: return res[0][0]
        else: return None

    def get_projects(self, user_id):
        sql="""SELECT * FROM projects 
WHERE user_id = ?"""
        return self.__select_data(sql, data = (user_id,))
        
    def get_project_id(self, project_name, user_id):
        return self.__select_data(sql='SELECT project_id FROM projects WHERE project_name = ? AND user_id = ?  ', data = (project_name, user_id,))[0][0]
        
    def get_skills(self):
        return self.__select_data(sql='SELECT * FROM skills')
    
    def get_project_skills(self, project_name):
        res = self.__select_data(sql='''SELECT skill_name FROM projects 
JOIN project_skills ON projects.project_id = project_skills.project_id 
JOIN skills ON skills.skill_id = project_skills.skill_id 
WHERE project_name = ?''', data = (project_name,) )
        return ', '.join([x[0] for x in res])
    
    def get_project_info(self, user_id, project_name):
        sql = """
SELECT project_name, description, url, status_name FROM projects 
JOIN status ON
status.status_id = projects.status_id
WHERE project_name=? AND user_id=?
"""
        return self.__select_data(sql=sql, data = (project_name, user_id))


    def update_projects(self, param, data):
        """
        param - название столбца (строка), data - кортеж (value, project_name, user_id)
        """
        sql = f"""UPDATE projects SET {param} = ? 
WHERE project_name = ? AND user_id = ?"""
        self.__executemany(sql, [data]) 


    def delete_project(self, user_id, project_id):
        """
        Удаляем связанные записи в project_skills, затем сам проект.
        """
        # сначала удалить связи
        sql = "DELETE FROM project_skills WHERE project_id = ?"
        self.__executemany(sql, [(project_id,)])
        # затем проект
        sql = """DELETE FROM projects 
WHERE user_id = ? AND project_id = ? """
        self.__executemany(sql, [(user_id, project_id)])
    
    def delete_skill(self, project_id, skill_id):
        # исправлено: удаляем связь в таблице project_skills, а не из таблицы skills
        sql = """DELETE FROM project_skills 
WHERE skill_id = ? AND project_id = ? """
        self.__executemany(sql, [(skill_id, project_id)])


if __name__ == "__main__":
    manager = DB_Manager(DATABASE)
    manager.default_insert()

    user_id = 1  # поставь свой user_id
    project_name = "Tele-Pokemon Bot"
    description = ("Телеграм-бот, который позволяет создать своего покемона с уникальными характеристиками")
    url = "https://t.me/telepokemon_bot"
    status_id = manager.get_status_id("В процессе разработки")

    manager.insert_project((user_id, project_name, url, status_id))

    # Если хочешь записать описание отдельно:
    manager.update_projects("description", (description, project_name, user_id))

    print("Проект успешно добавлен!")