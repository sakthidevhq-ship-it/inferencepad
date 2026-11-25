## p01: What is the difference between a GPU and an FPGA? Answer in 3 sentences.

### all-ram (400 tokens, length)

A GPU is a fixed‑function, massively parallel processor optimized for floating‑point and vector operations, while an FPGA is a reconfigurable array of logic blocks that can be programmed to implement custom digital circuits. GPUs excel at data‑parallel workloads like graphics and deep learning, offering high throughput with relatively simple programming models such as CUDA or OpenCL, whereas FPGAs provide fine‑grained control over hardware resources, enabling custom datapaths, lower latency, and power efficiency for specialized

### all-4G-m0 (400 tokens, length)

A GPU is a fixed‑function, massively parallel processor optimized for floating‑point and vector operations, while an FPGA is a reconfigurable array of logic blocks that can be programmed to implement custom digital circuits. GPUs excel at data‑parallel workloads like graphics and deep learning, offering high throughput with relatively simple programming models such as CUDA or OpenCL, whereas FPGAs provide fine‑grained control over hardware resources, enabling custom datapaths, lower latency, and power efficiency for specialized

### all-4G-m0.5 (200 tokens, stop)

A GPU is a fixed‑function, massively parallel processor built for high‑throughput floating‑point and vector operations, whereas an FPGA is a reconfigurable array of logic blocks that can be programmed to implement custom digital circuits. GPUs excel at data‑parallel workloads with predictable instruction streams, while FPGAs offer fine‑grained control and can be tailored to specific algorithms, often at lower power and higher latency. Thus, GPUs provide speed for standard workloads, whereas FPGAs provide flexibility and efficiency for specialized, custom logic.

## p02: A train leaves at 9:40 and arrives at 13:05. On the way it stops for 25 minutes in total. For how long was it actually moving?

### all-ram (400 tokens, length)



### all-4G-m0 (400 tokens, length)



### all-4G-m0.5 (400 tokens, length)



## p03: Write a Python function that returns the n-th Fibonacci number using a loop. Code only, no explanation.

### all-ram (148 tokens, stop)

```python
def fibonacci(n: int) -> int:
    if n <= 0:
        raise ValueError("n must be a positive integer")
    if n == 1:
        return 0
    if n == 2:
        return 1
    a, b = 0, 1
    for _ in range(2, n):
        a, b = b, a + b
    return b
```

### all-4G-m0 (148 tokens, stop)

```python
def fibonacci(n: int) -> int:
    if n <= 0:
        raise ValueError("n must be a positive integer")
    if n == 1:
        return 0
    if n == 2:
        return 1
    a, b = 0, 1
    for _ in range(2, n):
        a, b = b, a + b
    return b
```

### all-4G-m0.5 (133 tokens, stop)

```python
def fibonacci(n: int) -> int:
    if n <= 0:
        return 0
    elif n == 1:
        return 1
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b
```

## p04: Translate to Hindi: "The meeting is postponed to Monday because the manager is travelling."

### all-ram (400 tokens, length)



### all-4G-m0 (400 tokens, length)



### all-4G-m0.5 (400 tokens, length)



## p05: List the planets of the solar system in order from the Sun, one per line.

### all-ram (144 tokens, stop)

Mercury  
Venus  
Earth  
Mars  
Jupiter  
Saturn  
Uranus  
Neptun

### all-4G-m0 (144 tokens, stop)

Mercury  
Venus  
Earth  
Mars  
Jupiter  
Saturn  
Uranus  
Neptun

### all-4G-m0.5 (180 tokens, stop)

Mercury
Venus
Earth
Mars
Jupiter
Saturn
Uranus
Neptune

## p06: Compute 17 x 23 - 144 / 12. Show the steps briefly.

### all-ram (179 tokens, stop)

**Steps**

1. **Multiply**  
   \(17 \times 23 = 391\)

2. **Divide**  
   \(144 \div 12 = 12\)

3. **Subtract**  
   \(391 - 12 = 379\)

**Result:** \(17 \times 23 - 144 \div 12 = \boxed{379}\)

### all-4G-m0 (179 tokens, stop)

**Steps**

1. **Multiply**  
   \(17 \times 23 = 391\)

2. **Divide**  
   \(144 \div 12 = 12\)

3. **Subtract**  
   \(391 - 12 = 379\)

**Result:** \(17 \times 23 - 144 \div 12 = \boxed{379}\)

### all-4G-m0.5 (124 tokens, stop)

**Calculation**

1. \(17 \times 23 = 391\)  
2. \(144 \div 12 = 12\)  
3. \(391 - 12 = 379\)

**Result:** \(17 \times 23 - 144 / 12 = 379\)

## p07: What is the capital of Australia, and which two larger cities is it often confused with?

### all-ram (158 tokens, stop)

The capital of Australia is **Canberra**.  
Because Canberra is much smaller and less well‑known than the country’s two biggest cities, people often mix it up with:

- **Sydney** – the largest city and a major global metropolis.  
- **Melbourne** – the second‑largest city and a cultural hub.

So Canberra is the capital, while Sydney and Melbourne are the larger cities it’s frequently confused with.

### all-4G-m0 (158 tokens, stop)

The capital of Australia is **Canberra**.  
Because Canberra is much smaller and less well‑known than the country’s two biggest cities, people often mix it up with:

- **Sydney** – the largest city and a major global metropolis.  
- **Melbourne** – the second‑largest city and a cultural hub.

So Canberra is the capital, while Sydney and Melbourne are the larger cities it’s frequently confused with.

### all-4G-m0.5 (156 tokens, stop)

The capital of Australia is **Canberra**.  
Because Canberra is much smaller and less well‑known than the country’s two biggest cities, people often mix it up with:

- **Sydney** – the largest city and a major global hub.  
- **Melbourne** – the second‑largest city, famed for culture and commerce.

So Canberra is the capital, while Sydney and Melbourne are the larger cities it’s commonly confused with.

## p08: Explain what a page fault is in an operating system, in 3 sentences.

### all-ram (273 tokens, stop)

A page fault occurs when a program accesses a memory page that is not currently in physical RAM. The operating system then pauses the program, loads the required page from disk into RAM, and updates the page table. Once the page is in memory, the program resumes execution as if nothing happened.

### all-4G-m0 (273 tokens, stop)

A page fault occurs when a program accesses a memory page that is not currently in physical RAM. The operating system then pauses the program, loads the required page from disk into RAM, and updates the page table. Once the page is in memory, the program resumes execution as if nothing happened.

### all-4G-m0.5 (166 tokens, stop)

A page fault is an interrupt that occurs when a process tries to read or write a memory page that is not currently loaded into physical RAM. The operating system then pauses the process, loads the required page from secondary storage (e.g., a hard disk or SSD) into memory, and updates the page table to reflect the new location. Once the page is in RAM, the process resumes execution as if nothing had happened.

## p09: A SQL table orders(id, customer_id, amount, created_at). Write one query that returns the top 3 customers by total amount in 2025.

### all-ram (400 tokens, length)

Here’s a single‑statement query that gives you the three customers who spent the most in 2025, along with the total amount they spent:

```sql
SELECT
    customer_id,
    SUM(amount) AS total_amount
FROM
    orders
WHERE
    created_at >= '2025-01-01'          -- start of 2025
    AND created_at <  '2026-01-01'       -- before 2026
GROUP BY
    customer_id
ORDER BY
    total_amount DESC
LIMIT 3;   -- top 3 customers
```

**Explanation**

* `WHERE created_at >= '2025

### all-4G-m0 (400 tokens, length)

Here’s a single‑statement query that gives you the three customers who spent the most in 2025, along with the total amount they spent:

```sql
SELECT
    customer_id,
    SUM(amount) AS total_amount
FROM
    orders
WHERE
    created_at >= '2025-01-01'          -- start of 2025
    AND created_at <  '2026-01-01'       -- before 2026
GROUP BY
    customer_id
ORDER BY
    total_amount DESC
LIMIT 3;   -- top 3 customers
```

**Explanation**

* `WHERE created_at >= '2025

### all-4G-m0.5 (400 tokens, length)

Here’s a single‑statement query that pulls the three customers who spent the most in 2025:

```sql
SELECT
    customer_id,
    SUM(amount) AS total_amount
FROM
    orders
WHERE
    -- keep only rows that belong to the year 2025
    created_at >= '2025-01-01' AND created_at < '2026-01-01'
GROUP BY
    customer_id
ORDER BY
    total_amount DESC
LIMIT 3;          -- top 3 customers
```

**Explanation**

| Part | What it does |
|------|---------------|
| `WHERE created_at >= '2025-01-01' AND created_at

## p10: Summarise in one sentence: "TCP opens a connection with a three-way handshake. The client sends SYN, the server replies with SYN-ACK, and the client answers with ACK. Only then does data flow. This lets both sides agree on starting sequence numbers."

### all-ram (177 tokens, stop)

TCP establishes a connection with a three‑way handshake—client sends SYN, server replies SYN‑ACK, client sends ACK—after which data can flow and both sides agree on initial sequence numbers.

### all-4G-m0 (177 tokens, stop)

TCP establishes a connection with a three‑way handshake—client sends SYN, server replies SYN‑ACK, client sends ACK—after which data can flow and both sides agree on initial sequence numbers.

### all-4G-m0.5 (170 tokens, stop)

TCP establishes a connection with a three‑way handshake—client sends SYN, server replies SYN‑ACK, client replies ACK—after which data flows and both sides agree on initial sequence numbers.

