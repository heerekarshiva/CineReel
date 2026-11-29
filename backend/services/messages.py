"""Instagram-ready reply text (used by Phase 6; also returned by the dev API)."""
WELCOME = ("Welcome to CineReel 🎬\n\nSend me a movie reel, clip, screenshot or dialogue, "
           "and I'll try to find the movie.\n\nYou get 2 free movie searches every day!")
FAILED = ("I couldn't confidently identify this scene 😔\n\nTry sending:\n\n"
          "• A clearer screenshot\n• A 10–30 second video clip\n• The dialogue from the scene\n\n"
          "I'll try again!")
REEL_INACCESSIBLE = ("I received your reel link, but I can't access the actual video content from "
                     "this link.\n\nPlease upload the video clip or a screenshot directly so I can "
                     "analyze it 🎬")
LIMIT_REACHED = ("You've used your 2 free movie searches for today 🎬\n\nYour free searches reset "
                 "tomorrow.\n\nUpgrade to CineReel Pro for more searches.")


def identified(movie: dict, confidence: float) -> str:
    cast = ", ".join(movie["cast"][:4]) or "Not available"
    overview = movie["overview"][:280] or "No overview available."
    return (f"🎬 I found a possible match!\n\nMovie: {movie['title']}\n\n"
            f"Year: {movie['year'] or 'Unknown'}\n\nLanguage: {movie['language'] or 'Unknown'}\n\n"
            f"Cast: {cast}\n\nConfidence: ~{round(confidence * 100)}% (estimated)\n\n{overview}\n\n"
            "Send another clip if you'd like to find another movie!")

VIDEO_PENDING = ("Thanks for the video 🎬 I can't analyze video clips just yet.\n\n"
                 "Please send a clear screenshot of the scene, or type some of the dialogue, "
                 "and I'll try to find the movie.")
UNREADABLE = ("I couldn't open that file 😔 Please send a JPEG/PNG screenshot "
              "or type the dialogue from the scene.")
UNSUPPORTED = ("I can only work with screenshots, video clips or dialogue text right now. "
               "Send one of those and I'll try to find the movie 🎬")
ERROR = "Something went wrong on my side 😔 Please try again in a minute."
