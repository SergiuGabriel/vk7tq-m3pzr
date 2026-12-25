"""Afterwedd."""
import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()     # FIRST (see app.py): helper processes must never open a second app
    import sys
    if "--aw-subtitles" in sys.argv:     # the Subtitles window, its own process (no Afterwedd window, no app filters)
        import subtitles
        sys.exit(subtitles.child_main())
    if "--aw-upscale" in sys.argv:       # Windows: the Upscaler's process on the graphics card
        import upcard
        sys.exit(upcard.main())
    import app
    app.main()
