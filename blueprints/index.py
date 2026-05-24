from flask.blueprints import Blueprint
from flask import render_template,request,redirect,url_for,flash,session

index_bp=Blueprint("index",__name__)

@index_bp.route("/")
def index():
    """主页"""
    return render_template("index.html")