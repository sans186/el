from flask import Flask,blueprints

app=Flask(__name__)

def register_blueprint(app):
    from blueprints import  auth, user,lost_and_found, goods

    app.register_blueprint(auth)
    app.register_blueprint(user)
    app.register_blueprint(lost_and_found)
    app.register_blueprint(goods)



if __name__=="__main__":
    register_blueprint(app)
    app.run(debug=True)