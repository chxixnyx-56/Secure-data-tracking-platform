# ============================================================
# data_structures.py
# Core DSA implementations for Secure Data Tracking Platform
# ============================================================

# ──────────────────────────────────────────────
# 1. NODE for Linked List (Modification History)
# ──────────────────────────────────────────────
class ModificationNode:
    """Single node in the modification history linked list."""
    def __init__(self, record_id, field, old_value, new_value, modified_by, timestamp):
        self.record_id   = record_id
        self.field       = field
        self.old_value   = old_value
        self.new_value   = new_value
        self.modified_by = modified_by
        self.timestamp   = timestamp
        self.next        = None   # pointer to next modification

    def to_dict(self):
        return {
            "record_id":   self.record_id,
            "field":       self.field,
            "old_value":   self.old_value,
            "new_value":   self.new_value,
            "modified_by": self.modified_by,
            "timestamp":   self.timestamp,
        }


# ──────────────────────────────────────────────
# 2. LINKED LIST – Modification History
#    O(1) insert at head, O(n) traversal
# ──────────────────────────────────────────────
class ModificationHistory:
    """Singly linked list that stores the full audit trail for a record."""

    def __init__(self):
        self.head  = None
        self.size  = 0

    def add(self, record_id, field, old_value, new_value, modified_by, timestamp):
        """Insert a new modification at the head – O(1)."""
        node = ModificationNode(record_id, field, old_value, new_value, modified_by, timestamp)
        node.next  = self.head
        self.head  = node
        self.size += 1

    def get_all(self):
        """Return all modifications as a list (newest first) – O(n)."""
        result, current = [], self.head
        while current:
            result.append(current.to_dict())
            current = current.next
        return result

    def get_latest(self):
        """Return the most recent modification – O(1)."""
        return self.head.to_dict() if self.head else None

    def __len__(self):
        return self.size


# ──────────────────────────────────────────────
# 3. STACK – Undo / Rollback
#    O(1) push & pop
# ──────────────────────────────────────────────
class UndoStack:
    """LIFO stack to support undo operations on record fields."""

    def __init__(self):
        self._stack = []   # Python list used as underlying array

    def push(self, action):
        """Push an undo action – O(1) amortised."""
        self._stack.append(action)

    def pop(self):
        """Pop the last action to undo – O(1)."""
        return self._stack.pop() if self._stack else None

    def peek(self):
        """Inspect top without removing – O(1)."""
        return self._stack[-1] if self._stack else None

    def is_empty(self):
        return len(self._stack) == 0

    def size(self):
        return len(self._stack)

    def to_list(self):
        return list(reversed(self._stack))   # top first


# ──────────────────────────────────────────────
# 4. QUEUE – Data Processing Requests
#    O(1) enqueue & dequeue (using collections.deque)
# ──────────────────────────────────────────────
from collections import deque

class RequestQueue:
    """FIFO queue for pending data-processing / approval requests."""

    def __init__(self):
        self._queue = deque()

    def enqueue(self, request):
        """Add a request to the back – O(1)."""
        self._queue.append(request)

    def dequeue(self):
        """Remove a request from the front – O(1)."""
        return self._queue.popleft() if self._queue else None

    def peek(self):
        return self._queue[0] if self._queue else None

    def is_empty(self):
        return len(self._queue) == 0

    def size(self):
        return len(self._queue)

    def to_list(self):
        return list(self._queue)


# ──────────────────────────────────────────────
# 5. ARRAY-BASED RECORD STORE
#    Direct index access O(1), linear search O(n)
# ──────────────────────────────────────────────
class RecordStore:
    """
    Stores data records in a plain Python list (array).
    Each record is a dict: {id, name, email, role, data, created_by, created_at}
    """

    def __init__(self):
        self._records   = []   # array of record dicts
        self._id_index  = {}   # id -> list index for O(1) lookup by id

    # ── CRUD ──────────────────────────────────
    def insert(self, record: dict):
        """Append record and update index – O(1) amortised."""
        idx = len(self._records)
        self._records.append(record)
        self._id_index[record["id"]] = idx
        return record

    def get_by_id(self, record_id):
        """O(1) lookup via index map."""
        idx = self._id_index.get(record_id)
        if idx is None:
            return None
        return self._records[idx]

    def update_field(self, record_id, field, new_value):
        """Update a single field – O(1)."""
        idx = self._id_index.get(record_id)
        if idx is None:
            return False, "Record not found"
        old_value = self._records[idx].get(field)
        self._records[idx][field] = new_value
        return True, old_value

    def delete(self, record_id):
        """
        Soft-delete by marking record as deleted – O(1).
        (Hard delete would require O(n) index rebuild.)
        """
        idx = self._id_index.get(record_id)
        if idx is None:
            return False
        self._records[idx]["deleted"] = True
        return True

    def get_all(self, include_deleted=False):
        """Return all (non-deleted) records – O(n)."""
        if include_deleted:
            return list(self._records)
        return [r for r in self._records if not r.get("deleted", False)]

    def search(self, query: str):
        """Linear search across name/email/data fields – O(n)."""
        q = query.lower()
        return [
            r for r in self._records
            if not r.get("deleted", False)
            and (q in str(r.get("name",  "")).lower()
                 or q in str(r.get("email", "")).lower()
                 or q in str(r.get("data",  "")).lower())
        ]

    def count(self):
        return sum(1 for r in self._records if not r.get("deleted", False))


# ──────────────────────────────────────────────
# 6. HASH MAP – Fast record lookup by key-value
#    O(1) average lookup, insert, delete
# ──────────────────────────────────────────────
class HashMap:
    """
    Custom hash map for fast lookup of records using key-value mapping.
    Uses Python dict internally but wraps it with explicit hashing logic.
    """

    def __init__(self):
        self._buckets = {}

    def _hash_key(self, key):
        return hash(str(key)) & 0x7FFFFFFF  # always positive

    def put(self, key, value):
        """Insert or overwrite – O(1) average."""
        h = self._hash_key(key)
        self._buckets[h] = (key, value)

    def get(self, key, default=None):
        """Lookup by key – O(1) average."""
        h = self._hash_key(key)
        entry = self._buckets.get(h)
        if entry and entry[0] == key:
            return entry[1]
        return default

    def delete(self, key):
        """Remove a key – O(1) average."""
        h = self._hash_key(key)
        if h in self._buckets and self._buckets[h][0] == key:
            del self._buckets[h]
            return True
        return False

    def contains(self, key):
        h = self._hash_key(key)
        entry = self._buckets.get(h)
        return entry is not None and entry[0] == key

    def all_values(self):
        return [v for _, v in self._buckets.values()]

    def size(self):
        return len(self._buckets)


# ──────────────────────────────────────────────
# 7. BINARY SEARCH – Efficient sorted search
#    O(log n) on sorted lists
# ──────────────────────────────────────────────
class BinarySearch:
    """
    Efficient search of sorted records in O(log n) time.
    Records must be sorted by the target field before searching.
    """

    @staticmethod
    def search(records: list, field: str, target: str) -> int:
        """
        Returns the index of the matching record, or -1 if not found.
        Assumes records are sorted by `field` (case-insensitive).
        """
        lo, hi = 0, len(records) - 1
        target_lower = target.lower()
        while lo <= hi:
            mid = (lo + hi) // 2
            val = str(records[mid].get(field, "")).lower()
            if val == target_lower:
                return mid
            elif val < target_lower:
                lo = mid + 1
            else:
                hi = mid - 1
        return -1

    @staticmethod
    def search_range(records: list, field: str, prefix: str) -> list:
        """Return all records whose field starts with `prefix` – O(log n + k)."""
        prefix_lower = prefix.lower()
        result = []
        lo, hi = 0, len(records) - 1
        # Find leftmost match
        start = len(records)
        while lo <= hi:
            mid = (lo + hi) // 2
            val = str(records[mid].get(field, "")).lower()
            if val.startswith(prefix_lower):
                start = mid
                hi = mid - 1
            elif val < prefix_lower:
                lo = mid + 1
            else:
                hi = mid - 1
        idx = start
        while idx < len(records):
            val = str(records[idx].get(field, "")).lower()
            if val.startswith(prefix_lower):
                result.append(records[idx])
                idx += 1
            else:
                break
        return result


# ──────────────────────────────────────────────
# 8. SORTING – Multiple algorithms for records
#    Merge Sort O(n log n) | Quick Sort O(n log n) avg
# ──────────────────────────────────────────────
class SortingAlgorithms:
    """Arrange records in a specific order for easier viewing."""

    @staticmethod
    def merge_sort(records: list, key: str, reverse: bool = False) -> list:
        """
        Merge Sort – Efficient sorting of large datasets using divide and conquer.
        Stable sort, O(n log n) guaranteed.
        """
        if len(records) <= 1:
            return records[:]
        mid   = len(records) // 2
        left  = SortingAlgorithms.merge_sort(records[:mid],  key, reverse)
        right = SortingAlgorithms.merge_sort(records[mid:],  key, reverse)
        return SortingAlgorithms._merge(left, right, key, reverse)

    @staticmethod
    def _merge(left, right, key, reverse):
        result, i, j = [], 0, 0
        while i < len(left) and j < len(right):
            lv = str(left[i].get(key, "")).lower()
            rv = str(right[j].get(key, "")).lower()
            cond = lv <= rv if not reverse else lv >= rv
            if cond:
                result.append(left[i]);  i += 1
            else:
                result.append(right[j]); j += 1
        result.extend(left[i:])
        result.extend(right[j:])
        return result

    @staticmethod
    def quick_sort(records: list, key: str, reverse: bool = False) -> list:
        """Quick Sort – O(n log n) average, in-place style."""
        arr = records[:]
        SortingAlgorithms._quick(arr, 0, len(arr) - 1, key, reverse)
        return arr

    @staticmethod
    def _quick(arr, lo, hi, key, reverse):
        if lo < hi:
            p = SortingAlgorithms._partition(arr, lo, hi, key, reverse)
            SortingAlgorithms._quick(arr, lo,     p - 1, key, reverse)
            SortingAlgorithms._quick(arr, p + 1,  hi,    key, reverse)

    @staticmethod
    def _partition(arr, lo, hi, key, reverse):
        pivot = str(arr[hi].get(key, "")).lower()
        i = lo - 1
        for j in range(lo, hi):
            v = str(arr[j].get(key, "")).lower()
            cond = v <= pivot if not reverse else v >= pivot
            if cond:
                i += 1
                arr[i], arr[j] = arr[j], arr[i]
        arr[i + 1], arr[hi] = arr[hi], arr[i + 1]
        return i + 1


# ──────────────────────────────────────────────
# 9. PRIORITY QUEUE – High-priority requests first
#    O(log n) push/pop using min-heap
# ──────────────────────────────────────────────
import heapq

class PriorityQueue:
    """
    Process high-priority requests before normal requests.
    Lower priority number = processed first (1 = highest priority).
    """

    def __init__(self):
        self._heap   = []   # (priority, counter, item)
        self._counter = 0   # tie-breaker for equal priorities

    def push(self, item: dict, priority: int = 5):
        """Enqueue item with priority – O(log n)."""
        heapq.heappush(self._heap, (priority, self._counter, item))
        self._counter += 1

    def pop(self):
        """Dequeue highest-priority item – O(log n)."""
        if self._heap:
            _, _, item = heapq.heappop(self._heap)
            return item
        return None

    def peek(self):
        if self._heap:
            return self._heap[0][2]
        return None

    def is_empty(self):
        return len(self._heap) == 0

    def size(self):
        return len(self._heap)

    def to_list(self):
        """Return all items sorted by priority (non-destructive)."""
        return [item for _, _, item in sorted(self._heap)]


# ──────────────────────────────────────────────
# 10. DIVIDE AND CONQUER – Large data processing
#     Break large operations into smaller tasks
# ──────────────────────────────────────────────
class DivideAndConquer:
    """
    Break large data operations into smaller manageable tasks.
    Used for batch processing of records in chunks.
    """

    @staticmethod
    def process_in_chunks(records: list, chunk_size: int, fn):
        """
        Divide records into chunks of `chunk_size`, apply `fn` to each chunk,
        collect and return all results. O(n).
        """
        results = []
        for i in range(0, len(records), chunk_size):
            chunk = records[i:i + chunk_size]
            results.extend(fn(chunk))
        return results

    @staticmethod
    def parallel_search(records: list, query: str, fields: list, chunk_size: int = 50) -> list:
        """
        Divide records into chunks, search each chunk independently,
        merge results. Mimics parallel divide-and-conquer search.
        """
        q = query.lower()

        def search_chunk(chunk):
            return [
                r for r in chunk
                if any(q in str(r.get(f, "")).lower() for f in fields)
            ]

        return DivideAndConquer.process_in_chunks(records, chunk_size, search_chunk)

    @staticmethod
    def max_field(records: list, field: str):
        """Find max value of a field using divide-and-conquer recursion."""
        if not records:
            return None
        if len(records) == 1:
            return records[0].get(field)
        mid = len(records) // 2
        left_max  = DivideAndConquer.max_field(records[:mid],  field)
        right_max = DivideAndConquer.max_field(records[mid:], field)
        try:
            return left_max if str(left_max) >= str(right_max) else right_max
        except Exception:
            return left_max


