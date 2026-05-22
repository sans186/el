from flask import Flask,blueprints

app=Flask(__name__)

def register_blueprint(app):
    from blueprints.auth import auth_bp
    from blueprints.user import user_bp
    from blueprints.lost import lost_bp
    from blueprints.goods import goods_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(lost_bp)
    app.register_blueprint(goods_bp)



if __name__=="__main__":
    register_blueprint(app)
    app.run(debug=True)