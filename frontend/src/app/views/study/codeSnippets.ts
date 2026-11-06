/* The Code format: each engine's operation as short Python, with the lines
 * that each kind of engine step corresponds to.
 *
 * Read-only and hand-written to mirror backend/primnox2/study/engines/, so the
 * marked line is the one that did what the drawing shows. A step kind with no
 * entry marks nothing rather than guessing.
 *
 * The Code lab steps through these same lines: backend/primnox2/study/lab.py
 * names each program by its `key` and returns line numbers into `lines`, and
 * its tests run these lines as Python to check every one. Change a line here
 * and those tests say which trace no longer matches.
 */
import type { StudyLesson } from '@primnox/ui';

export interface Snippet {
  /* The Code lab's name for the program (study/lab.py). */
  key: string;
  file: string;
  title: string;
  lines: string[];
  /* Step kind -> 1-based line numbers. */
  marks: Record<string, number[]>;
}

const AVL: Snippet = {
  key: 'avl_insert',
  file: 'avl_insert.py',
  title: 'insert into an AVL tree',
  lines: [
    'def insert(node, key):',
    '    if node is None:',
    '        return Node(key)',
    '    if key < node.key:',
    '        node.left = insert(node.left, key)',
    '    else:',
    '        node.right = insert(node.right, key)',
    '    update_height(node)',
    '    b = height(node.left) - height(node.right)',
    '    if b > 1 and key < node.left.key:',
    '        return rotate_right(node)',
    '    if b < -1 and key > node.right.key:',
    '        return rotate_left(node)',
    '    if b > 1:',
    '        node.left = rotate_left(node.left)',
    '        return rotate_right(node)',
    '    if b < -1:',
    '        node.right = rotate_right(node.right)',
    '        return rotate_left(node)',
    '    return node',
  ],
  marks: {
    insert: [1, 2, 3, 4, 5, 6, 7],
    delete: [1],
    unbalanced: [8, 9],
    rotate_right: [10, 11, 16, 18],
    rotate_left: [12, 13, 15, 19],
  },
};

const SEARCH: Snippet = {
  key: 'binary_search',
  file: 'binary_search.py',
  title: 'binary search',
  lines: [
    'def binary_search(a, target):',
    '    lo, hi = 0, len(a) - 1',
    '    while lo <= hi:',
    '        mid = (lo + hi) // 2',
    '        if a[mid] == target:',
    '            return mid',
    '        if a[mid] < target:',
    '            lo = mid + 1',
    '        else:',
    '            hi = mid - 1',
    '    return None',
  ],
  marks: { start: [2], mid: [3, 4], found: [5, 6], move_lo: [7, 8], move_hi: [9, 10], not_found: [11] },
};

const INSERTION: Snippet = {
  key: 'insertion_sort',
  file: 'insertion_sort.py',
  title: 'insertion sort',
  lines: [
    'def insertion_sort(a):',
    '    for i in range(1, len(a)):',
    '        j = i',
    '        while j > 0 and a[j - 1] > a[j]:',
    '            a[j - 1], a[j] = a[j], a[j - 1]',
    '            j -= 1',
    '    return a',
  ],
  marks: { compare: [4], swap: [5, 6], placed: [2, 3], done: [7] },
};

const MERGE: Snippet = {
  key: 'merge_sort',
  file: 'merge_sort.py',
  title: 'merge sort',
  lines: [
    'def merge_sort(a, lo, hi):',
    '    if hi - lo <= 1:',
    '        return',
    '    mid = (lo + hi) // 2',
    '    merge_sort(a, lo, mid)',
    '    merge_sort(a, mid, hi)',
    '    left, right = a[lo:mid], a[mid:hi]',
    '    i = j = 0',
    '    for k in range(lo, hi):',
    '        if j == len(right) or (i < len(left) and left[i] <= right[j]):',
    '            a[k] = left[i]',
    '            i += 1',
    '        else:',
    '            a[k] = right[j]',
    '            j += 1',
  ],
  marks: { split: [4, 5, 6], compare: [10], write: [11, 14], merged: [9] },
};

const QUICK: Snippet = {
  key: 'quick_sort',
  file: 'quick_sort.py',
  title: 'quick sort',
  lines: [
    'def quick_sort(a, lo, hi):',
    '    if lo >= hi:',
    '        return',
    '    pivot = a[hi]',
    '    i = lo',
    '    for j in range(lo, hi):',
    '        if a[j] < pivot:',
    '            a[i], a[j] = a[j], a[i]',
    '            i += 1',
    '    a[i], a[hi] = a[hi], a[i]',
    '    quick_sort(a, lo, i - 1)',
    '    quick_sort(a, i + 1, hi)',
  ],
  marks: { pivot: [4, 5], compare: [6, 7], swap: [8, 9], placed: [10], done: [11, 12] },
};

const BFS: Snippet = {
  key: 'bfs',
  file: 'bfs.py',
  title: 'breadth-first search',
  lines: [
    'def bfs(graph, start):',
    '    order, seen = [], {start}',
    '    queue = deque([start])',
    '    while queue:',
    '        node = queue.popleft()',
    '        order.append(node)',
    '        for nxt in graph[node]:',
    '            if nxt not in seen:',
    '                seen.add(nxt)',
    '                queue.append(nxt)',
    '    return order',
  ],
  marks: { start: [2, 3], visit: [4, 5, 6, 7, 8, 9, 10], done: [11] },
};

const DFS: Snippet = {
  key: 'dfs',
  file: 'dfs.py',
  title: 'depth-first search',
  lines: [
    'def dfs(graph, start):',
    '    order, seen = [], set()',
    '    stack = [start]',
    '    while stack:',
    '        node = stack.pop()',
    '        if node in seen:',
    '            continue',
    '        seen.add(node)',
    '        order.append(node)',
    '        for nxt in reversed(graph[node]):',
    '            if nxt not in seen:',
    '                stack.append(nxt)',
    '    return order',
  ],
  marks: { start: [2, 3], visit: [4, 5, 8, 9, 10, 11, 12], done: [13] },
};

const STACK: Snippet = {
  key: 'stack',
  file: 'stack.py',
  title: 'a stack',
  lines: [
    'stack = []',
    'def push(value):',
    '    stack.append(value)',
    'def pop():',
    '    return stack.pop()',
  ],
  marks: { push: [2, 3], pop: [4, 5] },
};

const QUEUE: Snippet = {
  key: 'queue',
  file: 'queue.py',
  title: 'a queue',
  lines: [
    'queue = deque()',
    'def enqueue(value):',
    '    queue.append(value)',
    'def dequeue():',
    '    return queue.popleft()',
  ],
  marks: { enqueue: [2, 3], dequeue: [4, 5] },
};

/* Every program, by its Code lab key, in the order the lab lists them. */
export const PROGRAMS: Snippet[] = [SEARCH, INSERTION, MERGE, QUICK, BFS, DFS, STACK, QUEUE, AVL];

export const programByKey = (key: string): Snippet | null => PROGRAMS.find((p) => p.key === key) ?? null;

export function snippetFor(lesson: StudyLesson): Snippet | null {
  const engine = lesson.engine as { name?: string; params?: Record<string, unknown>; ops?: { op?: string; args?: Record<string, unknown> }[] } | null;
  switch (engine?.name) {
    case 'avl': return AVL;
    case 'search': return SEARCH;
    case 'linear': return engine.params?.kind === 'queue' ? QUEUE : STACK;
    case 'graph': return engine.ops?.[0]?.op === 'dfs' ? DFS : BFS;
    case 'sorting': {
      const algo = engine.ops?.[0]?.args?.algorithm;
      return algo === 'merge' ? MERGE : algo === 'quick' ? QUICK : INSERTION;
    }
    default: return null;
  }
}

export function markedLines(snippet: Snippet, kinds: string[]): Set<number> {
  const out = new Set<number>();
  for (const k of kinds) for (const n of snippet.marks[k] ?? []) out.add(n);
  return out;
}
