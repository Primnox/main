# PDF, Word, and a matching chart

Same rules as a deck: run it with `run_python`, write to the current directory
with a plain filename, and `print()` the result of `save()` so you can see the
file was actually written.

## PDF

    from primnox_docs import Report
    r = Report('heat.pdf', theme='paper', title='Urban Heat Islands',
               subtitle='A one-page briefing')
    r.heading('What causes them')
    r.text('Dense construction stores solar radiation and releases it after sunset.')
    r.bullets(['Asphalt absorbs heat', 'Fewer trees means less cooling'])
    r.table([['Surface', 'Peak temp'], ['Asphalt', '60 C'], ['Grass', '32 C']])
    print(r.save())

`title` `heading` `text` `bullets` `table` `callout` `picture`. `heading(text, level=2)`
is the smaller one. `table` takes a list of rows, each row a list, the first being the
header: long cells wrap, number columns line up on the right, and the header comes back
on the next page. `callout(text)` is the one thing to take away. `picture(path, caption)`
places an image: one the script made, one from the chat, or one out of a file the user gave.
`from primnox_change import pictures_from; files = pictures_from('plan.pdf')` takes those out.
Pages are numbered for you.

## Word

    from primnox_docs import Doc
    w = Doc('notes.docx', theme='sand', title='Field Notes')
    w.heading('Observations')
    w.text('The canopy dropped ambient temperature by four degrees.')
    w.bullets(['Measured at noon', 'Repeated over five days'])
    w.table([['Surface', 'Peak'], ['Asphalt', '60 C'], ['Grass', '32 C']])
    print(w.save())

The same calls as the PDF, plus `steps([...])` for a numbered list and
`callout(text, label='Note')`. Everything uses Word's own styles, so the navigation pane
and a table of contents work, and the user can restyle it all at once. Never type a dash
or a number to make a list.

## A chart that matches the document

`chart_style` returns matplotlib rcParams for any of the themes, so a figure
dropped into a `paper` report is not a default-blue matplotlib chart on a cream
page.

    import matplotlib
    matplotlib.use('Agg')
    from primnox_docs import chart_style
    matplotlib.rcParams.update(chart_style('midnight'))
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    ax.bar(['A', 'B', 'C'], [3, 7, 5])
    ax.set_title('Counts'); ax.set_xlabel('Group'); ax.set_ylabel('Count')
    fig.savefig('counts.png', dpi=150, bbox_inches='tight')

`matplotlib.use('Agg')` comes before the pyplot import. There is no display in
the sandbox, and the default backend will fail looking for one.

For a chart *inside* a deck, do not do this at all — `Deck.chart` produces a
native, editable PowerPoint chart, which a picture can never be.
