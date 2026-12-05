---
description: سجّل طلب جديد في data/orders.csv — مثال: /order أم علي، 3 مشكل، مدينة حمد، من الريل
argument-hint: الاسم، المنتج والعدد، المنطقة، من وين عرفنا
---
سجّل هذا الطلب: $ARGUMENTS

1. حوّله لسطر في `data/orders.csv` بالأعمدة:
   `date,customer,product,qty,unit_price,delivery_fee,area,source,customer_type,status,notes`
   - date: اليوم (YYYY-MM-DD) إلا إذا ذكر تاريخ ثاني.
   - product: بالاسم المعتمد في `data/monitor-config.json`. unit_price: السعر المعتمد (سعر العرض إذا العرض شغال — شيك `brain/campaign-*.md`).
   - delivery_fee: حسب المنطقة (مدينة حمد 2.5، المحرق 3، مجاني إذا العرض يغطيه).
   - customer_type: جديد / متكرر (دوّر على الاسم بالطلبات القديمة).
   - status: مؤكد (إلا إذا قال غير جذي). source: من وين عرفنا.
2. إذا ناقص "من وين عرفتنا" أو المنطقة: سجّل الموجود واسأل بو زينب عن الناقص.
3. شيك: مجموع بوكسات نفس اليوم تعدى 15؟ نبّه.
4. رد بسطر واحد: ✅ انسجل — المجموع + طلبات اليوم X/15 بوكس.
