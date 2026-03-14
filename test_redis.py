import redis


r = redis.Redis(
    host='localhost',
    port=6379,
    password="123456",
    decode_responses=True
)

r.set("hello", "world")
print(r.get("hello"))