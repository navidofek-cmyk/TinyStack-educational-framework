# Modely pro mini blog aplikaci
from tinystack import Column, Model, BelongsTo, HasMany


class User(Model):
    id = Column(int, primary_key=True)
    username = Column(str, nullable=False)
    password = Column(str, nullable=False)  # v reálu: hash, ne plaintext!
    posts = HasMany("Post", foreign_key="user_id")


class Post(Model):
    id = Column(int, primary_key=True)
    title = Column(str, nullable=False)
    body = Column(str, nullable=False)
    user_id = Column(int)
    author = BelongsTo("User", via="user_id")
    comments = HasMany("Comment", foreign_key="post_id")


class Comment(Model):
    id = Column(int, primary_key=True)
    text = Column(str, nullable=False)
    post_id = Column(int)
    user_id = Column(int)
    post = BelongsTo("Post", via="post_id")
    author = BelongsTo("User", via="user_id")
