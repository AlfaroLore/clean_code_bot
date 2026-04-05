import math,os,json
from datetime import datetime

d = {}
x = []

def calc(a,b,op):
    if op == 'add':
        return a+b
    elif op == 'sub':
        return a-b
    elif op == 'mul':
        return a*b
    elif op == 'div':
        if b==0:
            print("cant divide by 0")
            return None
        return a/b
    elif op=='pow':
        return a**b
    elif op=='sqrt':
        return math.sqrt(a)
    else:
        print("bad op")

def process(items):
    result = []
    for i in range(len(items)):
        item = items[i]
        if item != None:
            if type(item) == int or type(item) == float:
                if item > 0:
                    result.append(item * 2)
                elif item < 0:
                    result.append(abs(item))
                else:
                    result.append(0)
            else:
                result.append(str(item).upper())
    return result

class user:
    def __init__(self,n,e,a):
        self.n = n
        self.e = e
        self.a = a
        self.active = True
        self.history = []
        self.data = {}

    def update(self,n=None,e=None,a=None):
        if n != None:
            self.n = n
        if e != None:
            self.e = e
        if a != None:
            self.a = a

    def save(self):
        data = {'name':self.n,'email':self.e,'age':self.a,'active':self.active}
        with open('users.json','a') as f:
            f.write(json.dumps(data)+'\n')

    def log(self,action):
        ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.history.append(ts+': '+action)

    def get_info(self):
        return self.n,self.e,self.a

def load_users():
    users = []
    try:
        with open('users.json','r') as f:
            for line in f:
                d = json.loads(line)
                u = user(d['name'],d['email'],d['age'])
                u.active = d['active']
                users.append(u)
    except:
        pass
    return users

def find_user(users,email):
    for i in range(len(users)):
        if users[i].e == email:
            return users[i]
    return None

def stats(nums):
    if len(nums)==0:
        return None
    total=0
    for n in nums:
        total+=n
    avg=total/len(nums)
    sorted_nums=sorted(nums)
    if len(sorted_nums)%2==0:
        med=(sorted_nums[len(sorted_nums)//2-1]+sorted_nums[len(sorted_nums)//2])/2
    else:
        med=sorted_nums[len(sorted_nums)//2]
    return {'avg':avg,'med':med,'min':min(nums),'max':max(nums),'count':len(nums)}
