setTimeout(() => { throw new Error("late boom"); }, 10);
console.log("before");
