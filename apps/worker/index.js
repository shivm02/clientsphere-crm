const Redis = require('ioredis');
const redis = new Redis(process.env.REDIS_URL || 'redis://redis:6379');
redis.on('connect', () => console.log('ClientSphere Automation Worker connected to Redis'));
setInterval(() => {}, 60000);
