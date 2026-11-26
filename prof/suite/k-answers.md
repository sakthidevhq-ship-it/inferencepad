## p01: What is the difference between a GPU and an FPGA? Answer in 3 sentences.

### k4-ram (343 tokens, stop)

A GPU is a fixed‑function, massively parallel processor optimized for floating‑point, data‑parallel workloads, with many cores and high memory bandwidth. An FPGA is a field‑programmable array of logic blocks and interconnects that can be configured to implement custom digital circuits, offering fine‑grained control and lower power for specific tasks. Thus, GPUs excel at throughput‑heavy, data‑parallel tasks like graphics and deep learning, while FPGAs shine when you need custom logic, low latency, or energy efficiency for specialized workloads.

### k6-ram (207 tokens, stop)

A GPU is a fixed‑architecture processor built for highly parallel, data‑centric workloads, offering thousands of identical cores that excel at floating‑point and vector operations but are hard‑wired for a specific instruction set. An FPGA, by contrast, is a reconfigurable silicon fabric where you can program custom logic gates and pipelines, giving you the ability to tailor the hardware to a particular algorithm or protocol, albeit with lower clock speeds and higher design complexity. Thus, GPUs deliver high throughput for standard compute tasks, while FPGAs provide flexibility and efficiency for specialized, low‑latency or power‑constrained applications.

### k8-ram (175 tokens, stop)

A GPU is a fixed‑architecture processor designed for highly parallel floating‑point workloads, offering massive throughput but limited flexibility in its instruction set. An FPGA is a reconfigurable silicon chip that lets you build custom logic circuits, giving you fine‑grained control over data paths and lower power for specialized tasks. Thus, GPUs excel at general‑purpose graphics and deep‑learning workloads, while FPGAs shine when you need bespoke, low‑latency, or power‑efficient hardware.

## p02: A train leaves at 9:40 and arrives at 13:05. On the way it stops for 25 minutes in total. For how long was it actually moving?

### k4-ram (734 tokens, stop)

The train’s total elapsed time from departure to arrival is  

\[
13{:}05 - 9{:}40 = 3\text{ h }25\text{ min } = 205\text{ min}.
\]

During that interval it was stopped for a total of 25 min.  
Hence the time it was actually moving is

\[
205\text{ min} - 25\text{ min} = 180\text{ min} = 3\text{ h }.
\]

**Answer: 3 hours of motion.**

### k6-ram (424 tokens, stop)

The train’s total journey time is  

\[
13{:}05 - 9{:}40 = 3\text{ h }\,25\text{ min } = 205\text{ min}.
\]

It stopped for 25 min in total, so the time actually moving is  

\[
205\text{ min} - 25\text{ min} = 180\text{ min} = 3\text{ h}.
\]

**It was moving for 3 hours (180 minutes).**

### k8-ram (262 tokens, stop)

The train was moving for **3 hours** (180 minutes).

## p03: Write a Python function that returns the n-th Fibonacci number using a loop. Code only, no explanation.

### k4-ram (124 tokens, stop)

```python
def fibonacci(n: int) -> int:
    if n <= 0:
        raise ValueError("n must be a positive integer")
    a, b = 0, 1
    for _ in range(1, n):
        a, b = b, a + b
    return b
```

### k6-ram (390 tokens, stop)

def fib(n):
    if n < 0:
        raise ValueError("n must be non-negative")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a

### k8-ram (555 tokens, stop)

def fibonacci(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a

## p04: Translate to Hindi: "The meeting is postponed to Monday because the manager is travelling."

### k4-ram (1000 tokens, length)



### k6-ram (1000 tokens, length)



### k8-ram (1000 tokens, length)



## p05: List the planets of the solar system in order from the Sun, one per line.

### k4-ram (139 tokens, stop)

Mercury  
Venus  
Earth  
Mars  
Jupiter  
Saturn  
Uranus  
Neptune

### k6-ram (108 tokens, stop)

Mercury  
Venus  
Earth  
Mars  
Jupiter  
Saturn  
Uranus  
Neptune

### k8-ram (132 tokens, stop)

Mercury  
Venus  
Earth  
Mars  
Jupiter  
Saturn  
Uranus  
Neptune

## p06: Compute 17 x 23 - 144 / 12. Show the steps briefly.

### k4-ram (179 tokens, stop)

**Calculation**

1. **Multiply**  
   \(17 \times 23 = 391\)

2. **Divide**  
   \(144 \div 12 = 12\)

3. **Subtract**  
   \(391 - 12 = 379\)

**Result:** \(17 \times 23 - 144 \div 12 = \boxed{379}\)

### k6-ram (184 tokens, stop)

**Steps**

1. Multiply  
   \[
   17 \times 23 = 391
   \]

2. Divide  
   \[
   \frac{144}{12} = 12
   \]

3. Subtract  
   \[
   391 - 12 = 379
   \]

**Result:** \(379\)

### k8-ram (151 tokens, stop)

**Steps**

1. Multiply: \(17 \times 23 = 391\)  
2. Divide: \(144 \div 12 = 12\)  
3. Subtract: \(391 - 12 = 379\)

**Result:** \(379\)

## p07: What is the capital of Australia, and which two larger cities is it often confused with?

### k4-ram (164 tokens, stop)

The capital of Australia is **Canberra**.  
Because Canberra is much smaller and less well‑known than the country’s major urban centres, people often mistake it for:

- **Sydney** – the largest city and the most famous Australian metropolis.  
- **Melbourne** – the second‑largest city, also a major cultural and economic hub.

So Canberra is the capital, while Sydney and Melbourne are the two larger cities it’s commonly confused with.

### k6-ram (150 tokens, stop)

The capital of Australia is **Canberra**. It is often mistaken for the two larger, more famous cities:

- **Sydney** – the largest city and the most iconic Australian metropolis.
- **Melbourne** – the second‑largest city, known for its culture and arts.

Canberra is smaller and less well‑known internationally, so people frequently confuse it with Sydney or Melbourne.

### k8-ram (166 tokens, stop)

The capital of Australia is **Canberra**. It is often confused with the two larger, more well‑known cities:

- **Sydney** – the largest city and the most famous Australian metropolis.
- **Melbourne** – the second‑largest city, also a major cultural and economic hub.

Both Sydney and Melbourne are far bigger than Canberra, so people sometimes mix them up when referring to the capital.

## p08: Explain what a page fault is in an operating system, in 3 sentences.

### k4-ram (202 tokens, stop)

A page fault occurs when a program tries to access a memory page that is not currently loaded into RAM. The operating system pauses the program, loads the required page from disk into memory, and updates the page table. Once the page is in memory, the program resumes execution as if nothing happened.

### k6-ram (274 tokens, stop)

A page fault occurs when a process attempts to access a memory page that is not currently loaded into RAM. The operating system interrupts the process, retrieves the required page from secondary storage (e.g., disk), and updates the page table to map the virtual address to the physical frame. After the page is loaded, the process resumes execution as if the fault never happened.

### k8-ram (155 tokens, stop)

A page fault occurs when a process attempts to read or write a memory page that is not currently loaded into physical RAM. The operating system’s memory manager then pauses the process, retrieves the required page from secondary storage (disk or swap space), and updates the page table to reflect its new location. Once the page is loaded, the process resumes execution, and the fault is resolved.

## p09: A SQL table orders(id, customer_id, amount, created_at). Write one query that returns the top 3 customers by total amount in 2025.

### k4-ram (577 tokens, stop)

Here’s a single‑statement query that gives you the three customers who spent the most in 2025, together with the total amount they spent:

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
LIMIT 3;          -- or TOP 3 in SQL Server
```

**Explanation**

* `WHERE created_at >= '2025-01-01' AND created_at < '2026-01-01'`  
  – Keeps only orders that occurred during the year 2025.

* `SUM(amount)` aggregates the order amounts per customer.

* `GROUP BY customer_id` groups the rows by customer.

* `ORDER BY total_amount DESC` sorts the customers from highest to lowest total.

* `LIMIT 3` (or `TOP 3` in SQL Server) returns only the top three customers.

If you need the query to be compatible with a specific SQL dialect, just replace `LIMIT 3` with the appropriate syntax (`TOP 3` for SQL Server, `FETCH FIRST 3 ROWS ONLY` for Oracle, etc.).

### k6-ram (495 tokens, stop)

```sql
-- Top 3 customers by total amount in the year 2025
SELECT
    customer_id,
    SUM(amount) AS total_amount
FROM
    orders
WHERE
    created_at >= '2025-01-01'          -- start of 2025
    AND created_at <  '2026-01-01'      -- before start of 2026
GROUP BY
    customer_id
ORDER BY
    total_amount DESC
LIMIT 3;
```

This query:

1. Filters orders to only those created in 2025.  
2. Groups the remaining rows by `customer_id`.  
3. Calculates the total amount per customer.  
4. Orders the results by that total in descending order.  
5. Returns only the first three rows – the top‑3 customers.

### k8-ram (640 tokens, stop)

Here’s a single‑statement query that pulls the three customers with the highest total order amount for the year 2025:

```sql
SELECT
    customer_id,
    SUM(amount) AS total_amount
FROM orders
WHERE created_at >= '2025-01-01' AND created_at < '2026-01-01'
GROUP BY customer_id
ORDER BY total_amount DESC
LIMIT 3;
```

**Explanation**

* `created_at >= '2025-01-01' AND created_at < '2026-01-01'`  
  – selects all orders whose timestamp falls within the year 2025 (inclusive of 2025‑01‑01 and exclusive of 2026‑01‑01).

* `GROUP BY customer_id` – aggregates the amounts per customer.

* `SUM(amount) AS total_amount` – computes the total amount for each customer.

* `ORDER BY total_amount DESC` – sorts customers from highest to lowest total.

* `LIMIT 3` – returns only the top three customers.

If your database supports a `YEAR()` function, you could also write the filter as `WHERE YEAR(created_at) = 2025`. The query works in most SQL dialects (MySQL, PostgreSQL, SQL Server, etc.).

## p10: Summarise in one sentence: "TCP opens a connection with a three-way handshake. The client sends SYN, the server replies with SYN-ACK, and the client answers with ACK. Only then does data flow. This lets both sides agree on starting sequence numbers."

### k4-ram (180 tokens, stop)

TCP establishes a connection with a three‑way handshake—client sends SYN, server replies SYN‑ACK, client replies ACK—after which data can flow and both sides agree on initial sequence numbers.

### k6-ram (183 tokens, stop)

TCP establishes a connection through a three‑way handshake: the client sends SYN, the server replies with SYN‑ACK, the client sends ACK, and only then does data flow, allowing both sides to agree on initial sequence numbers.

### k8-ram (180 tokens, stop)

TCP establishes a connection via a three‑way handshake: the client sends SYN, the server replies with SYN‑ACK, the client sends ACK, and only then does data flow, allowing both sides to agree on initial sequence numbers.

