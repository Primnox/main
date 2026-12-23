---
title: Study
lead: Lessons that are drawn as they are explained.
---
Ask to be taught something and Primnox opens a lesson:

```text
Teach me how a binary search tree stays balanced.
```

The words come from the model. The drawings are worked out by code, step by step, so a picture can't disagree with what the algorithm does.

## What it can draw

Sorting, searching, stacks, queues and lists, binary search trees and their rotations, graphs and how they are walked, sequences, diagrams, and maths.

## In a lesson

Go forward and back through the steps (the `←` and `→` keys work too), answer the questions along the way, and ask about what you see. Lessons are written in the language you ask in, and wait for you under **Library › Lessons**.

### Questions along the way

At a few steps the lesson stops and asks what comes next, before it shows you. Pick an answer, or skip it. Trying first, even wrongly, helps you remember.

Where Primnox can work out the drawing, it works out the answer too. Elsewhere, as in biology or history, your model writes the questions once the lesson is done. You can already read while it does. Primnox drops any whose answer isn't in the next step's own words, and any the model answers differently when asked again. A wrong choice that could be argued to be right is taken out too. Change how many under **Settings › Tuning** (*drawing.questions*).

### Ask out loud

Press the microphone beside **Send** and ask. It ends by itself when you stop speaking, and your question is answered. Press it again to finish sooner, or <kbd>Esc</kbd> to drop it. If Primnox isn't sure of a word, it leaves the question in the box for you to check first.

What you say is turned into words on your computer. The recording isn't sent anywhere or saved, only the words are used, like a question you typed. Primnox listens for the lesson's own words, so names like Dijkstra come out right more often.

The first time, Primnox downloads speech recognition (about 300 MB, once). A question can be up to 30 seconds long, in the language you like. Windows may ask whether Primnox can use the microphone. It isn't ready on a Mac yet.

### Have it read aloud

Press the speaker beside **Play**. The lesson plays, and each step is read while its drawing moves. At a question it reads the choices, waits for your answer, tells you if you were right and goes on by itself.

Ask something and it goes quiet, reads you the answer, then picks up where it stopped. With the microphone you can go through a whole lesson by talking and listening. **Story** has the speaker too, and so does each answer beside the lesson.

It stays on for the next lesson, but a lesson you open says nothing until you press something. Primnox uses a voice that is installed on your computer, never an online one. If there is no speaker, your computer has none: on Windows, add one under **Settings › Time & language › Speech**.

### Five ways to see it

The buttons above a lesson show the same lesson another way:

| Way | What you get |
|---|---|
| **Visual** | The drawing, step by step. |
| **Story** | The lesson told as a story, a scene for each step, with the drawing above it and a list of what stands for what. Type something you like, such as football or cooking, and press **Tell another** to have it told with that. |
| **Text** | All of it to read, with its pictures. |
| **Code** | The method in Python, on the line this step is at. |
| **Simulate** | Something to try out yourself. |

A greyed-out button means this lesson doesn't have that one.

### Simulate

Change something and see what happens. Under each one is a short list of things to manage ("Fit 7 keys into 3 levels", "Trap the light: make all of it bounce back"), ticked off as you get there.

- **What Primnox can draw** runs on your own numbers: add and delete keys in a tree, sort your own list and compare five sorts on it, search it, fill a stack or a queue, rewire a graph, stretch and move a curve, take a part out of a diagram to see what depended on it.
- **Twelve science models** move as you drag a slider: a throw, a pendulum, a spring, two waves, a ray of light, two resistors, a gas, radioactive decay, a growing population, an outbreak, a market price, and money earning interest. A lesson on one of these has it by itself.

The results are worked out by code, not by the model. Each science model says under it what it leaves out.

### Keeping in mind

The card on the left is what your tutor answers from: your goal, the step you are on, your level, the questions you asked and the facts on the drawing. Change it and the next answer follows.

- **Edit** the goal or the level to say it your way: "Pass Friday's exam", "I know plain search trees already".
- **Remove** what is in the way. Take out this step's prediction and the tutor stops holding back its answer.
- **Put back** undoes either.

Ask "and why is that?" and it knows what you asked before.

### If a lesson is cut short

Close Primnox while a lesson is being written, or lose the model halfway, and the lesson goes on when you next open it, from the step it was at. Your answers and notes stay. Steps the model never wrote have simpler wording from Primnox until then, and the lesson says so.

If the daily limit for paid models ran out, **Allow more today** has the rest written. If the model's wording didn't pass its accuracy checks, **Try those steps again** asks for just those.

## Courses

Add a course under **Library › Lessons**, then add its syllabus, slides, notes or textbook. Primnox reads them and lays the course out by itself: chapter by chapter, one lesson for each topic, with the pages each one is on. A 300-page textbook takes about a minute.

- **Up next** is the one to do now. Press **Start this lesson** and it is written from those pages, and quotes them. When you finish it, the next one is offered.
- Half way through a lesson, Primnox starts writing the next one, so it is there when you get to it: the map says **Ready to read**. It does this only with a model on your own computer, and stops whenever you or anything else needs the model. Turn it off under **Settings › Tuning** (*drawing.ahead*).
- With an exam date, the map says how many lessons a day or a week get you through in time, leaving the last days for review.
- **I know this** ticks a topic off without a lesson. **Skip** takes out what your course doesn't cover. Both work on a whole chapter, and **Put back** undoes them.
- If you add lecture notes and a textbook, the notes decide what the course is. What only the textbook has is listed at the end, out of the count.

Topics come from the document's own bookmarks, contents page or headings, without a model. For slides, or notes without headings, your model reads the start of each page to find them. It can't lay out a scan with no text in it.

### Practice exams

A course page has a **Practice exam** card. Choose how many questions, and whether they are on what you've covered or the whole course, then press **Write my exam**.

- Your model writes each question from a page of your own material. Primnox keeps it only if its answer is on that page and the model picks the same one when asked again without being told. Sorting, trees, graphs, equations and the like get fresh examples that Primnox works out itself.
- You can start with the questions there are, or leave and come back. Nothing says how you are doing until you hand it in, and you can change any answer until then. The clock is only there to practise with: going over it stops nothing.
- Afterwards you see your mark by chapter, and for each question you missed the answer, the sentence that proves it and its page. **Learn this** starts the lesson on it. What you missed on a lesson you've finished comes back in Review.

## Review

Finish a lesson and it becomes a few questions, by itself: there are no cards to make. They come back just before you'd forget them, first after a day or three, then after weeks. **Library › Lessons** says how many wait today, and so does a tile on Home.

| Kind of question | Where it comes from |
|---|---|
| New example each time | Primnox makes it as it asks: a new tree, a new list, new numbers. It works out the answer with the same code that draws lessons, so you practise the method and can't learn the answer by heart. |
| From your lesson | A prediction the lesson asked you. |
| From memory | Your model writes it from what the lesson said. Type your answer or just think of it, look, and say whether you knew it. Your model says how close you were; you decide. |

Numbers pick an answer and <kbd>Enter</kbd> goes on. A question you miss comes round again before the end. **I guessed** takes a lucky answer back, **See the lesson** opens the step it is from, and **Never ask this again** puts it away.

To be asked about a lesson at once, press **Quiz me on it now** at its end. **Practise anyway** asks what isn't due yet.

### Before an exam

Give a course its exam date. Everything in it then gets one last look in the three days before, and the course page shows what you'd get right on the day if you stopped now. Move the date and the plan moves with it.

A study day ends at four in the morning, so working past midnight still counts as the same evening. How many questions a round asks, how many new ones a day brings and how sure you want to be are in [Tuning](tuning.html).

## From a chat

A plain request to be taught opens a lesson straight away. When a reply turns into teaching, Primnox offers to open it as one. Say **Not now** and it goes on as a chat.

Studying from your own notes? Attach them, and the lesson uses them.
